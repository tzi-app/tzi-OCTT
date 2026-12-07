"""
Mock OCSP responder: the OCSP service of the Test System in TC_C_50, TC_C_51, TC_C_52 and TC_M_24.

It answers like the OCSP responder of a CA (IETF RFC 6960):
- It takes a request by POST, the DER encoded OCSPRequest as the body, or by GET, the request base64 encoded and
  URL-encoded after the path of the responder's URL (RFC 6960, Appendix A.1).
- It reads each CertID of the request: hash algorithm, issuer name hash, issuer key hash and serial number. A request
  can have several.
- It answers with a basic OCSP response with a single response about each of those certificates: good, revoked or
  unknown. The answer is current (thisUpdate a few minutes ago, nextUpdate a day ahead) and carries the nonce of the
  request, if the request has one.
- The answer is signed by the CA that issued the certificates, which it names by its key hash. For a sub-CA the
  response carries the sub-CA certificate, so that the CSMS can follow it to the root.
- It refuses a request about a certificate of an issuer it does not know, and a request about certificates of more
  than one issuer, since one response has one signer and a CA answers only for the certificates it issued
  ("unauthorized": the responder cannot answer authoritatively, RFC 6960 section 2.3). It refuses a request it cannot
  read ("malformedRequest").
- It logs each answer, and why it refused a request.

The cryptography library reads OCSP requests, and builds OCSP responses, about one certificate only. For a request
with several CertIDs, the responder reads each CertID as a request of its own, and joins the single responses that
cryptography builds for them into one response, which it signs again.

By default it answers for the CAs of the configured (V2G) certificate chain (contract_pki.py):
certs/v2g_root_ca and certs/contract_sub_ca. A CSMS that verifies OCSP answers only takes them when
it trusts certs/v2g_root_ca.pem (tzi-csms: CONTRACT_CERTIFICATE_TRUSTED_CA_PEM_PATH).

Every request is recorded, so that a test can check what the CSMS asked about: each CertID of the requests that it
could read in `requests`, and the requests that it could not read in `malformed_requests`.

Usage:
    responder = MockOCSPResponder(port=19080, cert_status="good")
    responder.start()
    ...
    responder.stop()
"""

import base64
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
from urllib.parse import unquote

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509 import ocsp

import contract_pki
from utils import LocalHTTPServer

_log = logging.getLogger(__name__)

_CERT_STATUSES = {
    'good': ocsp.OCSPCertStatus.GOOD,
    'revoked': ocsp.OCSPCertStatus.REVOKED,
    'unknown': ocsp.OCSPCertStatus.UNKNOWN,
}

_SEQUENCE = 0x30


def _issuer_hashes(issuer, algorithm):
    """(issuerNameHash, issuerKeyHash) of a CertID about a certificate that `issuer` issued
    (RFC 6960 section 4.1.1): the hashes of the issuer's distinguished name and of its public
    key, with `algorithm`."""
    name_hash = hashes.Hash(algorithm)
    name_hash.update(issuer.subject.public_bytes())
    # cryptography takes the key hash from the issuer passed in, and the name hash from the issuer
    # field of the certificate passed in, so only the key hash of this request is the issuer's.
    key_hash = ocsp.OCSPRequestBuilder().add_certificate(issuer, issuer, algorithm).build().issuer_key_hash
    return name_hash.finalize(), key_hash


def _unsuccessful(status):
    return ocsp.OCSPResponseBuilder.build_unsuccessful(status).public_bytes(serialization.Encoding.DER)


def _der_elements(data):
    """The DER elements that follow one another in `data`, as (tag, contents, encoding). Raises ValueError for data that
    is not DER."""
    elements, offset = [], 0
    while offset < len(data):
        if offset + 2 > len(data) or data[offset] & 0x1f == 0x1f:
            raise ValueError("not DER")
        tag, length, start = data[offset], data[offset + 1], offset + 2
        if length & 0x80:
            count = length & 0x7f
            if not 0 < count <= 4 or start + count > len(data):
                raise ValueError("not DER")
            length, start = int.from_bytes(data[start:start + count], 'big'), start + count
        if start + length > len(data):
            raise ValueError("not DER")
        elements.append((tag, data[start:start + length], data[offset:start + length]))
        offset = start + length
    return elements


def _der(tag, contents):
    """The DER encoding of an element with this tag and these contents."""
    if len(contents) < 0x80:
        return bytes([tag, len(contents)]) + contents
    length = len(contents).to_bytes((len(contents).bit_length() + 7) // 8, 'big')
    return bytes([tag, 0x80 | len(length)]) + length + contents


def _single_element(data, tag=_SEQUENCE):
    """The contents of `data`, which is one DER element with this tag. Raises ValueError otherwise."""
    elements = _der_elements(data)
    if len(elements) != 1 or elements[0][0] != tag:
        raise ValueError("not the expected DER element")
    return elements[0][1]


def _single_requests(request_der):
    """The OCSP requests about one certificate each that an OCSP request about one or more certificates amounts to,
    loaded by cryptography: the request itself when it has one CertID; for each of several CertIDs the same
    request with only that CertID's Request in its requestList (and no signature). Raises ValueError for a request that
    cannot be read, or that has no CertID."""
    try:
        return [ocsp.load_der_ocsp_request(request_der)]
    except NotImplementedError:  # cryptography reads a request with one CertID only
        pass
    # OCSPRequest ::= SEQUENCE { tbsRequest TBSRequest, optionalSignature [0] EXPLICIT Signature OPTIONAL }
    # TBSRequest ::= SEQUENCE { version [0], requestorName [1], requestList SEQUENCE OF Request, requestExtensions [2] }
    tbs_request = _der_elements(_single_element(request_der))[0]
    if tbs_request[0] != _SEQUENCE:
        raise ValueError("no tbsRequest")
    fields = _der_elements(tbs_request[1])
    request_lists = [contents for tag, contents, _ in fields if tag == _SEQUENCE]
    if len(request_lists) != 1:
        raise ValueError("no requestList")
    requests = _der_elements(request_lists[0])
    if not requests:
        raise ValueError("no CertID")
    return [ocsp.load_der_ocsp_request(_der(_SEQUENCE, _der(_SEQUENCE, b''.join(
        _der(_SEQUENCE, request) if tag == _SEQUENCE else encoding for tag, _, encoding in fields))))
        for _, _, request in requests]


def _get_request_der(path):
    """The DER encoded OCSPRequest of a GET request: '{url}/{url-encoding of base-64 encoding of the DER encoding of the
    OCSPRequest}' (RFC 6960, Appendix A.1). The responder does not know the path of the URL that the CSMS was given, so
    it takes the longest end of the request's path, after a '/', that decodes to a DER SEQUENCE. None when none does."""
    segments = path.split('?', 1)[0].split('/')
    for start in range(1, len(segments)):
        encoded = unquote('/'.join(segments[start:]))
        try:
            der = base64.b64decode(encoded + '=' * (-len(encoded) % 4), validate=True)
            _single_element(der)
        except ValueError:  # binascii.Error is a ValueError too
            continue
        return der
    return None


def _sign(private_key, data):
    """The signature of `data` with SHA-256 and `private_key`, as OCSPResponseBuilder.sign(private_key, SHA256())
    makes it."""
    if isinstance(private_key, ec.EllipticCurvePrivateKey):
        return private_key.sign(data, ec.ECDSA(hashes.SHA256()))
    if isinstance(private_key, rsa.RSAPrivateKey):
        return private_key.sign(data, padding.PKCS1v15(), hashes.SHA256())
    raise TypeError(f"Cannot sign with a {type(private_key).__name__}")


def _joined_response(responses, signer_key):
    """One basic OCSP response with the single responses of `responses`, basic OCSP responses about one certificate
    each that cryptography built with the same signer, responder ID and nonce: the first of them, with all their
    single responses in its responses list (RFC 6960 section 4.2.1), signed again with `signer_key`."""
    def parts(response_der):
        # OCSPResponse ::= SEQUENCE { responseStatus ENUMERATED, responseBytes [0] EXPLICIT SEQUENCE {
        #     responseType OBJECT IDENTIFIER, response OCTET STRING (BasicOCSPResponse) } }
        status, response_bytes = _der_elements(_single_element(response_der))
        response_type, response = _der_elements(_single_element(response_bytes[1]))
        # BasicOCSPResponse ::= SEQUENCE { tbsResponseData ResponseData, signatureAlgorithm, signature BIT STRING,
        #     certs [0] EXPLICIT SEQUENCE OF Certificate OPTIONAL }
        tbs_response_data, signature_algorithm, _, *certs = _der_elements(_single_element(response[1]))
        # ResponseData ::= SEQUENCE { version [0], responderID, producedAt, responses SEQUENCE OF SingleResponse,
        #     responseExtensions [1] }: responses is its only universal SEQUENCE
        return status, response_type, _der_elements(tbs_response_data[1]), signature_algorithm, certs

    status, response_type, fields, signature_algorithm, certs = parts(responses[0])
    single_responses = b''.join(next(contents for tag, contents, _ in parts(response)[2] if tag == _SEQUENCE)
                                for response in responses)
    tbs_response_data = _der(_SEQUENCE, b''.join(_der(_SEQUENCE, single_responses) if tag == _SEQUENCE else encoding
                                                 for tag, _, encoding in fields))
    basic_response = _der(_SEQUENCE, tbs_response_data + signature_algorithm[2]
                          + _der(0x03, b'\x00' + _sign(signer_key, tbs_response_data))
                          + b''.join(encoding for _, _, encoding in certs))
    return _der(_SEQUENCE, status[2] + _der(0xa0, _der(_SEQUENCE, response_type[2] + _der(0x04, basic_response))))


@dataclass
class ReceivedOCSPRequest:
    """A CertID of an OCSP request the responder received."""
    hash_algorithm: hashes.HashAlgorithm
    issuer_name_hash: bytes
    issuer_key_hash: bytes
    serial_number: int

    def is_about(self, certificate, issuer):
        """Whether the request asks about `certificate`, issued by `issuer`."""
        return (self.serial_number == certificate.serial_number
                and (self.issuer_name_hash, self.issuer_key_hash) == _issuer_hashes(issuer, self.hash_algorithm))


class MockOCSPResponder:
    """A threaded OCSP responder for the CAs of the configured certificate chain."""

    def __init__(self, port: int = 19080, cert_status: str = "good", revoked_serials=(), issuers=None):
        """
        cert_status: the status it gives every certificate it is asked about: "good", "revoked" or
            "unknown".
        revoked_serials: serial numbers of certificates it answers are revoked, whatever cert_status
            says.
        issuers: (certificate, private key) of each CA it answers for. Default: the root and the
            sub-CA of the configured chain.
        """
        if cert_status not in _CERT_STATUSES:
            raise ValueError(f"cert_status must be one of {sorted(_CERT_STATUSES)}, not {cert_status!r}")
        self.port = port
        self.cert_status = cert_status
        self.revoked_serials = set(revoked_serials)
        if issuers is None:
            issuers = [(contract_pki.load_certificate(name), contract_pki.load_private_key(name))
                       for name in (contract_pki.ROOT_CA, contract_pki.SUB_CA)]
        self.issuers = issuers
        # Each CertID of the requests it could read (ReceivedOCSPRequest), and the requests it could not read, as
        # (HTTP method, the body of a POST or the path of a GET)
        self.requests = []
        self.malformed_requests = []
        self.requests_received = 0
        self._server = None
        self._thread = None

    def _signer(self, request):
        """(certificate, private key) of the CA that issued the certificate a request about one certificate is about,
        or None for an issuer the responder does not know."""
        cert_id_issuer = (request.issuer_name_hash, request.issuer_key_hash)
        return next(((certificate, key) for certificate, key in self.issuers
                     if _issuer_hashes(certificate, request.hash_algorithm) == cert_id_issuer), None)

    def _single_response(self, request, signer_certificate, signer_key):
        """The basic OCSP response about the certificate of a request about one certificate, by its issuer."""
        revoked = self.cert_status == 'revoked' or request.serial_number in self.revoked_serials
        now = datetime.now(timezone.utc)
        builder = ocsp.OCSPResponseBuilder().add_response_by_hash(
            issuer_name_hash=request.issuer_name_hash,
            issuer_key_hash=request.issuer_key_hash,
            serial_number=request.serial_number,
            algorithm=request.hash_algorithm,
            cert_status=ocsp.OCSPCertStatus.REVOKED if revoked else _CERT_STATUSES[self.cert_status],
            this_update=now - timedelta(minutes=5),
            next_update=now + timedelta(days=1),
            revocation_time=now - timedelta(days=1) if revoked else None,
            revocation_reason=x509.ReasonFlags.cessation_of_operation if revoked else None,
        ).responder_id(ocsp.OCSPResponderEncoding.HASH, signer_certificate)
        if signer_certificate.issuer != signer_certificate.subject:
            # A sub-CA: the CSMS knows the root, not the sub-CA.
            builder = builder.certificates([signer_certificate])
        try:
            nonce = request.extensions.get_extension_for_class(x509.OCSPNonce).value.nonce
            builder = builder.add_extension(x509.OCSPNonce(nonce), critical=False)
        except x509.ExtensionNotFound:
            pass
        return builder.sign(signer_key, hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    def response_to(self, request_der: bytes, method: str = 'POST', received=None) -> bytes:
        """The DER encoded OCSP response to a DER encoded OCSP request (None: a GET request whose path holds no
        request). method and received (default request_der: the body of a POST, the path of a GET) go into the record
        of a request that the responder cannot read."""
        try:
            requests = _single_requests(request_der or b'')
            cert_ids = [ReceivedOCSPRequest(request.hash_algorithm, request.issuer_name_hash,
                                            request.issuer_key_hash, request.serial_number) for request in requests]
        except Exception as error:
            self.malformed_requests.append((method, request_der if received is None else received))
            _log.warning(f"Mock OCSP responder: {method} request that is not an OCSP request with a CertID "
                         f"({error}): malformedRequest")
            return _unsuccessful(ocsp.OCSPResponseStatus.MALFORMED_REQUEST)
        self.requests.extend(cert_ids)
        serials = ', '.join(f"{cert_id.serial_number:X}" for cert_id in cert_ids)

        signers = [self._signer(request) for request in requests]
        if None in signers:
            _log.warning(f"Mock OCSP responder: {method} request about a certificate of an issuer it does not know "
                         f"(serial numbers {serials}): unauthorized")
            return _unsuccessful(ocsp.OCSPResponseStatus.UNAUTHORIZED)
        signer_certificate, signer_key = signers[0]
        if any(signer[0] != signer_certificate for signer in signers):
            _log.warning(f"Mock OCSP responder: {method} request about certificates of more than one issuer (serial "
                         f"numbers {serials}): one response has one signer, and a CA answers only for the "
                         f"certificates it issued: unauthorized")
            return _unsuccessful(ocsp.OCSPResponseStatus.UNAUTHORIZED)

        try:
            responses = [self._single_response(request, signer_certificate, signer_key) for request in requests]
            response = responses[0] if len(responses) == 1 else _joined_response(responses, signer_key)
        except Exception as error:
            _log.error(f"Mock OCSP responder: no response to a {method} request about serial numbers {serials} "
                       f"({error!r}): internalError")
            return _unsuccessful(ocsp.OCSPResponseStatus.INTERNAL_ERROR)
        _log.info(f"Mock OCSP responder: {method} request about {len(requests)} certificate(s) (serial numbers "
                  f"{serials}) of {signer_certificate.subject.rfc4514_string()}: answered")
        return response

    def start(self):
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self._answer('POST', self.rfile.read(int(self.headers.get('Content-Length', 0))))

            def do_GET(self):
                self._answer('GET', _get_request_der(self.path), received=self.path)

            def _answer(self, method, request_der, received=None):
                parent.requests_received += 1
                response = parent.response_to(request_der, method, received)
                self.send_response(200)
                self.send_header('Content-Type', 'application/ocsp-response')
                self.send_header('Content-Length', str(len(response)))
                self.end_headers()
                self.wfile.write(response)

            def log_message(self, format, *args):
                pass  # suppress request logging

        self._server = LocalHTTPServer(('localhost', self.port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self):
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._thread.join(timeout=5)
            self._server = None
            self._thread = None
