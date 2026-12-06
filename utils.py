import asyncio
import functools
import json
import os
import random
import socketserver
import ssl
from http.server import HTTPServer
import jsonschema
import base64
from pathlib import Path
from urllib.parse import urlparse
from dataclasses import asdict
import humps
import logging
from datetime import datetime, timedelta, timezone
import uuid
import re
import sys
import websockets
from websockets.exceptions import InvalidHandshake
from websockets.legacy.client import WebSocketClientProtocol
logging.basicConfig(level=logging.INFO)

_UTILS_DIR = Path(__file__).resolve().parent
_SCHEMA_DIR = _UTILS_DIR / 'schema'
_PROJECT_SCHEMA_DIR = _UTILS_DIR.parent / 'schema'
_VERSIONED_SCHEMA_DIRS = (
    _UTILS_DIR / '2.0.1' / 'schema',
    _UTILS_DIR / '2.1' / 'schema',
    _UTILS_DIR / '1.6' / 'schema',
)


def _resolve_path(path_value):
    path = Path(path_value)
    if path.is_absolute():
        return str(path)

    candidates = (
        Path.cwd() / path,
        _UTILS_DIR / path,
        _UTILS_DIR.parent / path,
    )
    for candidate in candidates:
        if candidate.exists():
            return str(candidate.resolve())
    return str((_UTILS_DIR / path).resolve())

def get_basic_auth_headers(username, password):
    auth_string = base64.b64encode(f"{username}:{password}".encode()).decode()
    headers = {
        "Authorization": f"Basic {auth_string}"
    }

    return headers


def validate_schema(data, schema_file_name):
    schema_candidates = [
        _SCHEMA_DIR / schema_file_name,
        _PROJECT_SCHEMA_DIR / schema_file_name,
    ]
    schema_candidates.extend(directory / schema_file_name for directory in _VERSIONED_SCHEMA_DIRS)

    schema_path = None
    for candidate in schema_candidates:
        if candidate.exists():
            schema_path = candidate
            break
    if schema_path is None:
        # Keep the same exception type, but surface all attempted roots.
        attempted = ', '.join(str(path.parent) for path in schema_candidates)
        raise FileNotFoundError(
            f"Schema '{schema_file_name}' not found. Tried: {attempted}"
        )

    schema_file_name = str(schema_path)
    with open(schema_file_name) as schema_file:
        schema = json.load(schema_file)
        data = humps.camelize(asdict(data))
        data = _remove_nones(data)
        try:
            is_valid, errors = validate_json_draft06(instance=data, schema=schema)
            if not is_valid:
                logging.info(errors)

            return is_valid
        except jsonschema.exceptions.ValidationError as err:
            logging.info(err.message)
            return False


def validate_json_draft06(instance, schema):
    validator = jsonschema.Draft6Validator(schema)

    errors = []
    for error in sorted(validator.iter_errors(instance), key=str):
        # Format error message with path
        path = ' -> '.join(str(p) for p in error.path) if error.path else 'root'
        errors.append(f"{path}: {error.message}")

    return len(errors) == 0, errors


def _remove_nones(data, depth=0):
    if depth > 5:
        return data

    if isinstance(data, dict):
        return {
            k: _remove_nones(v, depth + 1)
            for k, v in data.items()
            if v is not None and _remove_nones(v, depth + 1) is not None
        }
    elif isinstance(data, (list, tuple)):
        cleaned = [_remove_nones(x, depth + 1) for x in data if x is not None]
        return type(data)(cleaned)

    return data

def build_default_ssl_context():
    """Build an SSL context for wss:// connections using TLS_CA_CERT env var.
    Falls back to no cert verification for local dev when TLS_CA_CERT is unset."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ca_cert = os.environ.get('TLS_CA_CERT')
    if ca_cert:
        ctx.load_verify_locations(_resolve_path(ca_cert))
    else:
        ctx.verify_mode = ssl.CERT_NONE
    ctx.check_hostname = False
    return ctx


def create_ssl_context(ca_cert=None, client_cert=None, client_key=None,
                       max_tls_version=None, check_hostname=True):
    """Create SSL context for TLS WebSocket connections."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if not check_hostname:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    if ca_cert:
        ctx.load_verify_locations(_resolve_path(ca_cert))
    if client_cert:
        cert_path = _resolve_path(client_cert)
        key_path = _resolve_path(client_key) if client_key else None
        ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
    if max_tls_version:
        ctx.maximum_version = max_tls_version
    return ctx


def get_tls_info(ws):
    """Extract TLS version, cipher, and peer cert from a websocket."""
    ssl_obj = ws.transport.get_extra_info('ssl_object')
    if not ssl_obj:
        return None
    return {
        'tls_version': ssl_obj.version(),
        'cipher': ssl_obj.cipher(),
        'peer_cert': ssl_obj.getpeercert(),
        'peer_cert_der': ssl_obj.getpeercert(binary_form=True),
    }


def validate_cert_key_size(der_cert):
    """Validate certificate public key meets OCPP minimum size requirements.
    RSA/DSA: >= 2048 bits, ECC: >= 224 bits.
    """
    from cryptography.x509 import load_der_x509_certificate
    from cryptography.hazmat.primitives.asymmetric import rsa, dsa, ec

    cert = load_der_x509_certificate(der_cert)
    public_key = cert.public_key()
    key_size = public_key.key_size

    if isinstance(public_key, (rsa.RSAPublicKey, dsa.DSAPublicKey)):
        assert key_size >= 2048, \
            f"RSA/DSA key must be at least 2048 bits, got {key_size}"
    elif isinstance(public_key, ec.EllipticCurvePublicKey):
        assert key_size >= 224, \
            f"ECC key must be at least 224 bits, got {key_size}"

    return key_size


def validate_cert_x509_pem(der_cert):
    """Validate that the certificate is valid X.509 and can be encoded as PEM."""
    from cryptography.x509 import load_der_x509_certificate
    from cryptography.hazmat.primitives.serialization import Encoding

    cert = load_der_x509_certificate(der_cert)
    pem_bytes = cert.public_bytes(Encoding.PEM)
    pem_str = pem_bytes.decode('utf-8')
    assert pem_str.startswith('-----BEGIN CERTIFICATE-----'), \
        "Certificate is not in valid X.509 PEM format"
    assert '-----END CERTIFICATE-----' in pem_str, \
        "Certificate is not in valid X.509 PEM format"
    return pem_str


def generate_csr(common_name, country=None, organization=None, organizational_unit=None):
    """Generate a CSR and private key for certificate signing tests.
    The subject is the common name, with the country, organization and organizational unit
    that are given.
    Returns (csr_pem_str, private_key).
    """
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography import x509
    from cryptography.x509.oid import NameOID

    subject = []
    if country:
        subject.append(x509.NameAttribute(NameOID.COUNTRY_NAME, country))
    if organization:
        subject.append(x509.NameAttribute(NameOID.ORGANIZATION_NAME, organization))
    if organizational_unit:
        subject.append(x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, organizational_unit))
    subject.append(x509.NameAttribute(NameOID.COMMON_NAME, common_name))

    private_key = ec.generate_private_key(ec.SECP256R1())
    csr = x509.CertificateSigningRequestBuilder().subject_name(
        x509.Name(subject)
    ).sign(private_key, hashes.SHA256())
    csr_pem = csr.public_bytes(serialization.Encoding.PEM).decode()
    return csr_pem, private_key


def station_csr(common_name):
    """A CSR as the station generates it: for a new key pair, based on the configured Country, Organization and
    OrganizationalUnit (CONFIGURED_CSR_COUNTRY, CONFIGURED_CSR_ORGANIZATION, CONFIGURED_CSR_ORGANIZATIONAL_UNIT).
    "The subject field of the certificate SHALL contain the organization name of the certificate owner in the O
    (organizationName) RDN" (A00.FR.509). Returns (csr in PEM, private key)."""
    return generate_csr(
        common_name,
        country=os.environ['CONFIGURED_CSR_COUNTRY'],
        organization=os.environ['CONFIGURED_CSR_ORGANIZATION'],
        organizational_unit=os.environ['CONFIGURED_CSR_ORGANIZATIONAL_UNIT'],
    )


def station_serial_number():
    """The unique serial number of the Charging Station: the CN of its client certificate (TLS_CLIENT_CERT). The
    certificates that the station has the CSMS sign for it carry it as their CN as well: "For the Charging Station
    certificate, the subject field SHALL contain a CN (commonName) RDN which consists of the unique serial number of
    the Charging Station" (A00.FR.511; the same in the 1.6 security whitepaper), which the CSMS checks (A00.FR.405)."""
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    with open(_resolve_path(os.environ['TLS_CLIENT_CERT']), 'rb') as f:
        certificate = x509.load_pem_x509_certificate(f.read())
    return certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value


def save_private_key_to_temp(private_key):
    """Save a private key to a temporary file, return the path."""
    import tempfile
    from cryptography.hazmat.primitives import serialization

    key_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )
    f = tempfile.NamedTemporaryFile(mode='wb', suffix='.pem', delete=False)
    f.write(key_bytes)
    f.close()
    return f.name


def save_cert_chain_to_temp(cert_chain_pem):
    """Save a PEM certificate chain string to a temporary file, return the path."""
    import tempfile

    f = tempfile.NamedTemporaryFile(mode='w', suffix='.pem', delete=False)
    f.write(cert_chain_pem)
    f.close()
    return f.name


# The certificates that tests have the CSMS send, as the test cases name them: "<The configured certificate of the
# specified certificateType>", and the configured signingCertificate and signature of a firmware update. OCPP requires
# a PEM encoded X.509 certificate in all of them (OCPP 2.0.1 Part 2; the 1.6 security whitepaper). The CSMS root
# certificate (OCPP 1.6: Central System root certificate) is certs/ca.pem, which issued the CSMS's server certificate,
# and the V2G root certificate is certs/v2g_root_ca.pem. The other root certificates, and a firmware signing certificate
# issued by the Manufacturer root certificate, are made for the test run.
_ROOT_CERTIFICATE_FILES = {
    'CSMSRootCertificate': 'certs/ca.pem',
    'CentralSystemRootCertificate': 'certs/ca.pem',
    'V2GRootCertificate': 'certs/v2g_root_ca.pem',
}
_GENERATED_ROOT_CERTIFICATES = {
    'ManufacturerRootCertificate': 'TZI OCTT Manufacturer Root CA',
    'MORootCertificate': 'TZI OCTT MO Root CA',
    'OEMRootCertificate': 'TZI OCTT OEM Root CA',
}
# What the firmware signature is a signature of: the firmware locations of the tests are not real files.
_TEST_FIRMWARE = b'tzi-OCTT test firmware'


def _new_certificate(common_name, issuer=None, ca=True, extended_key_usage=None):
    """A new certificate and its P-256 key: self-signed, or issued by `issuer`, a (certificate, key) pair."""
    import datetime as dt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, 'TZI Test'),
                      x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    issuer_certificate, issuer_key = issuer if issuer else (None, key)
    now = dt.datetime.now(dt.timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(issuer_certificate.subject if issuer_certificate else name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=3650 if ca else 730))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                     data_encipherment=False, key_agreement=False, key_cert_sign=ca, crl_sign=ca,
                                     encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()), critical=False)
    )
    if extended_key_usage:
        builder = builder.add_extension(x509.ExtendedKeyUsage(extended_key_usage), critical=False)
    return builder.sign(issuer_key, hashes.SHA256()), key


@functools.lru_cache(maxsize=None)
def _generated_root(certificate_type):
    return _new_certificate(_GENERATED_ROOT_CERTIFICATES[certificate_type])


@functools.lru_cache(maxsize=None)
def _firmware_signing():
    from cryptography.x509.oid import ExtendedKeyUsageOID
    return _new_certificate('TZI OCTT Firmware Signing', issuer=_generated_root('ManufacturerRootCertificate'),
                            ca=False, extended_key_usage=[ExtendedKeyUsageOID.CODE_SIGNING])


def _pem(certificate):
    from cryptography.hazmat.primitives.serialization import Encoding
    return certificate.public_bytes(Encoding.PEM).decode('ascii')


def configured_certificate(certificate_type):
    """<The configured certificate of the specified certificateType>: a PEM encoded X.509 root certificate."""
    if certificate_type in _ROOT_CERTIFICATE_FILES:
        from cryptography import x509
        with open(_resolve_path(_ROOT_CERTIFICATE_FILES[certificate_type]), 'rb') as f:
            return _pem(x509.load_pem_x509_certificate(f.read()))
    return _pem(_generated_root(certificate_type)[0])


def firmware_signing_certificate():
    """<Configured signingCertificate>: the PEM encoded X.509 certificate that the firmware is signed with, issued by
    the Manufacturer root certificate (configured_certificate('ManufacturerRootCertificate'))."""
    return _pem(_firmware_signing()[0])


@functools.lru_cache(maxsize=None)
def firmware_signature(valid=True):
    """<Configured signature>: a base64 encoded ECDSA (SHA-256) firmware signature made with the key of
    firmware_signing_certificate(). With valid=False it is made with another key, so that it does not match the
    certificate (the InvalidSignature test cases). The same value for the whole test run."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    key = _firmware_signing()[1] if valid else ec.generate_private_key(ec.SECP256R1())
    return base64.b64encode(key.sign(_TEST_FIRMWARE, ec.ECDSA(hashes.SHA256()))).decode('ascii')


# Sample EXI requests of the EV, made once from certificates in certs/.
_EV_CERTIFICATE_REQUESTS = 'certs/ev_certificate_requests.json'


def ev_certificate_request(message, schema='urn:iso:15118:2:2013:MsgDef', **contents):
    """The exiRequest of a Get15118EVCertificateRequest: "Raw CertificateInstallationReq request from EV, Base64
    encoded" (OCPP 2.0.1 Part 2), or the EV's CertificateUpdateReq for an update (M02). `message` is
    'CertificateInstallationReq' or 'CertificateUpdateReq', `schema` the iso15118SchemaVersion of the request.
    `contents` are values of the request that the test also sends in fields of its own, by their ISO 15118 names, such
    as MaximumContractCertificateChains (M01.FR.03): the request should carry the same.

    The requests in certs/ev_certificate_requests.json are samples, EXI encoded and signed. They carry or name
    certificates of certs/, whose fingerprints the file records. When one of those certificates has changed since, or
    the test sends other values than the sample carries, the sample is still sent, with a warning: the CSMS passes the
    request on as it is, and only a certificate provisioning service behind it may refuse it. To send other requests,
    replace the samples."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    with open(_resolve_path(_EV_CERTIFICATE_REQUESTS)) as f:
        request = json.load(f)[schema][message]
    for path, fingerprint in request['certificates'].items():
        try:
            with open(_resolve_path(path), 'rb') as f:
                current = x509.load_pem_x509_certificate(f.read()).fingerprint(hashes.SHA256()).hex()
        except FileNotFoundError:
            logging.warning(f"The sample {message} ({_EV_CERTIFICATE_REQUESTS}) carries or names {path}, which is "
                            f"missing: it is sent as it is")
            continue
        if current != fingerprint:
            logging.warning(f"The sample {message} ({_EV_CERTIFICATE_REQUESTS}) carries or names an earlier {path} "
                            f"than the one in certs/: it is sent as it is")
    for name, value in contents.items():
        carried = request.get('contents', {}).get(name)
        if carried != value:
            logging.warning(f"The sample {message} ({_EV_CERTIFICATE_REQUESTS}) carries {name} {carried}, the test "
                            f"sends {value}")
    return request['exiRequest']


def same_certificate(pem, expected_pem):
    """Whether `pem` holds the same X.509 certificate as `expected_pem`, however its PEM text is laid out."""
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    try:
        return (x509.load_pem_x509_certificate(pem.encode()).public_bytes(Encoding.DER)
                == x509.load_pem_x509_certificate(expected_pem.encode()).public_bytes(Encoding.DER))
    except (ValueError, TypeError, AttributeError):
        return False


class LocalHTTPServer(HTTPServer):
    """An HTTPServer for the mock services of the Test System.

    HTTPServer looks up the fully qualified name of its host when it binds. For localhost
    that can take tens of seconds on some machines, and the mock services do not use the name.
    """

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


_station_connections = []

_OCPP_MESSAGE_TYPE = re.compile(r'\s*\[\s*(\d+)')

# The transactions that the test stations have started and not ended, by station ID: transaction ID -> what ending
# it takes. A test ends them at its end (StopsWhenQuiet.stop_when_quiet), or close_station_connections() does after
# a test that failed before its end.
_open_transactions = {}


def _ocpp_message_type(message):
    """The MessageTypeId of an OCPP-J message (2 CALL, 3 CALLRESULT, 4 CALLERROR, ...), or None."""
    match = _OCPP_MESSAGE_TYPE.match(message) if isinstance(message, str) else None
    return int(match.group(1)) if match else None


# The OCPP message log of the station classes (pytest --log-messages): end_open_transactions writes its messages
# to it too, in the same form.
_LOG_MESSAGES = '--log-messages' in sys.argv
_MESSAGE_TYPE_NAMES = {2: 'CALL', 3: 'CALL_RESULT', 4: 'CALL_ERROR'}


def _log_ocpp_message(direction, message):
    """Writes an OCPP-J message, a list, to the OCPP message log, when it is on."""
    if not _LOG_MESSAGES:
        return
    kind, unique_id = message[0], message[1]
    name = _MESSAGE_TYPE_NAMES.get(kind, f'UNKNOWN({kind})')
    if kind == 2:
        header, payload = f"{direction} [{name}] {message[2]} (id={unique_id})", message[3]
    elif kind == 3:
        header, payload = f"{direction} [{name}] (id={unique_id})", message[2]
    elif kind == 4:
        header = f"{direction} [{name}] {message[2]}: {message[3]} (id={unique_id})"
        payload = message[4] if len(message) > 4 else {}
    else:
        header, payload = f"{direction} [{name}] (id={unique_id})", message[2:]
    logging.getLogger('ocpp.messages').info(f"{header}\n{json.dumps(payload, indent=2)}")


def _ocpp_message(message):
    """An OCPP-J message as a list, or None."""
    try:
        parsed = json.loads(message)
    except (TypeError, ValueError):
        return None
    return parsed if isinstance(parsed, list) and len(parsed) >= 3 else None


def _energy_register_wh(sampled_value):
    """The Wh of an OCPP 1.6 SampledValue of Energy.Active.Import.Register, the default measurand, or None."""
    if sampled_value.get('measurand', 'Energy.Active.Import.Register') != 'Energy.Active.Import.Register':
        return None
    try:
        value = float(sampled_value['value'])
    except (KeyError, TypeError, ValueError):
        return None
    factor = {'Wh': 1, 'kWh': 1000}.get(sampled_value.get('unit', 'Wh'))
    return value * factor if factor else None


class StationConnection(WebSocketClientProtocol):
    """The WebSocket connection of a test station. It keeps count of the station's OCPP traffic: when the station last
    received or sent a message, and how many requests (CALLs) of the CSMS it has not answered yet. It also notes the
    transactions that the station starts and ends (_open_transactions), so that a test can end the ones its scenario
    leaves running (end_open_transactions)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.last_traffic = 0.0  # event loop time
        self.unanswered_calls = 0
        self._starts = {}      # message ID of an OCPP 1.6 StartTransaction.req -> its payload
        self._own_calls = {}   # message ID of a request of end_open_transactions -> the future of its answer

    @property
    def station_id(self):
        """The station ID: the last part of the path of the connection's URL."""
        return (getattr(self, 'path', None) or '').rstrip('/').rsplit('/', 1)[-1] or None

    async def recv(self):
        while True:
            message = await super().recv()
            self.last_traffic = asyncio.get_running_loop().time()
            kind = _ocpp_message_type(message)
            if kind == 2:
                self.unanswered_calls += 1
            elif kind in (3, 4) and (self._starts or self._own_calls):
                parsed = _ocpp_message(message)
                answer = self._own_calls.pop(parsed[1], None) if parsed else None
                if answer is not None:
                    if not answer.done():
                        answer.set_result(parsed)
                    continue  # the answer to a request of end_open_transactions, not of the station
                start = self._starts.pop(parsed[1], None) if parsed else None
                if start is not None and kind == 3 and isinstance(parsed[2], dict) and 'transactionId' in parsed[2]:
                    _open_transactions.setdefault(self.station_id, {})[parsed[2]['transactionId']] = {
                        'version': '1.6', 'meter': start.get('meterStart', 0)}
            return message

    async def send(self, message):
        await super().send(message)
        kind = _ocpp_message_type(message)
        if kind in (3, 4) and self.unanswered_calls:
            self.unanswered_calls -= 1
        elif kind == 2:
            self._note_request(message)
        self.last_traffic = asyncio.get_running_loop().time()

    def _note_request(self, message):
        """Notes the transactions that a request of the station starts, ends, or reports a meter value of."""
        parsed = _ocpp_message(message)
        if not parsed or len(parsed) < 4 or not isinstance(parsed[3], dict):
            return
        message_id, action, payload = parsed[1], parsed[2], parsed[3]
        transactions = _open_transactions.setdefault(self.station_id, {})
        if action == 'StartTransaction':
            self._starts[message_id] = payload
        elif action == 'StopTransaction':
            transactions.pop(payload.get('transactionId'), None)
        elif action == 'MeterValues' and payload.get('transactionId') in transactions:
            for meter_value in payload.get('meterValue') or []:
                for sampled_value in meter_value.get('sampledValue') or []:
                    wh = _energy_register_wh(sampled_value)
                    if wh is not None:
                        transactions[payload['transactionId']]['meter'] = wh
        elif action == 'TransactionEvent':
            transaction_id = (payload.get('transactionInfo') or {}).get('transactionId')
            if transaction_id is None:
                return
            if payload.get('eventType') == 'Ended':
                transactions.pop(transaction_id, None)
                return
            transaction = transactions.setdefault(transaction_id, {'version': '2', 'seq_no': -1})
            transaction['seq_no'] = max(transaction['seq_no'], payload.get('seqNo', -1))
            if payload.get('evse'):
                transaction.setdefault('evse', payload['evse'])

    async def end_open_transactions(self, timeout=5):
        """Ends the transactions that the station has started and not ended, as when the driver unplugs: a
        StopTransaction.req with reason EVDisconnected (OCPP 1.6), a TransactionEventRequest Ended with triggerReason
        EVCommunicationLost and stoppedReason EVDisconnected (OCPP 2.0.1 and 2.1). Many scenarios end with a
        transaction running; a CSMS that keeps it open counts it against the idTag in the next test (ConcurrentTx).

        The station's message loop hands the answers to this method. When the loop no longer runs, the CSMS still gets
        the requests, but nothing reads its answers: each request then waits `timeout` seconds. With --log-messages,
        the requests and answers are in the OCPP message log, marked "(end of test)"."""
        transactions = _open_transactions.get(self.station_id) or {}
        for transaction_id, transaction in list(transactions.items()):
            if not self.open:
                return
            if transaction['version'] == '1.6':
                action, payload = 'StopTransaction', {
                    'transactionId': transaction_id, 'meterStop': int(transaction['meter'] or 0),
                    'timestamp': now_iso(), 'reason': 'EVDisconnected'}
            else:
                action, payload = 'TransactionEvent', {
                    'eventType': 'Ended', 'timestamp': now_iso(), 'triggerReason': 'EVCommunicationLost',
                    'seqNo': transaction['seq_no'] + 1,
                    'transactionInfo': {'transactionId': transaction_id, 'stoppedReason': 'EVDisconnected'}}
                if transaction.get('evse'):
                    payload['evse'] = transaction['evse']
            message_id = str(uuid.uuid4())
            answer = asyncio.get_running_loop().create_future()
            self._own_calls[message_id] = answer
            logging.info(f"{self.station_id}: ending transaction {transaction_id}, which the test left running")
            try:
                _log_ocpp_message('\nCP  >>> (end of test)', [2, message_id, action, payload])
                await self.send(json.dumps([2, message_id, action, payload]))
                result = await asyncio.wait_for(answer, timeout)
                _log_ocpp_message('\nCSMS >>> (end of test)', result)
                if result[0] == 4:
                    logging.warning(f"{self.station_id}: the CSMS refused to end transaction {transaction_id}: "
                                    f"{result[2:4]}")
            except asyncio.TimeoutError:
                logging.warning(f"{self.station_id}: no answer within {timeout} s to the end of transaction "
                                f"{transaction_id}")
            except Exception as error:
                logging.warning(f"{self.station_id}: ending transaction {transaction_id} failed: {error!r}")
            finally:
                self._own_calls.pop(message_id, None)
                transactions.pop(transaction_id, None)

    async def wait_until_quiet(self, message_loop, quiet=None, max_wait=None):
        """Returns once the station has answered every request of the CSMS and nothing has come in or gone out for
        `quiet` seconds (default CSMS_CLOSE_QUIET); after `max_wait` seconds at most (default CSMS_CLOSE_MAX_WAIT);
        or as soon as the connection or the station's message loop, a task (None: not known), has ended."""
        quiet = float(os.environ.get('CSMS_CLOSE_QUIET', '0.5')) if quiet is None else quiet
        max_wait = float(os.environ.get('CSMS_CLOSE_MAX_WAIT', '5')) if max_wait is None else max_wait
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max_wait
        while self.open and (message_loop is None or not message_loop.done()):
            now = loop.time()
            idle = now - self.last_traffic
            if not self.unanswered_calls and idle >= quiet:
                return
            if now >= deadline:
                if self.unanswered_calls:
                    logging.warning(f"The station stops with {self.unanswered_calls} request(s) of the CSMS "
                                    f"unanswered, after {max_wait} s")
                return
            await asyncio.sleep(min(max(quiet - idle, 0.05), deadline - now))


class StopsWhenQuiet:
    """For a test station class: stop_when_quiet(), with which a test stops its station at the end."""

    async def stop_when_quiet(self, message_loop):
        """Stops the station's message loop, the task of its start(), at the end of a test: it first ends the
        transactions that the test left running (StationConnection.end_open_transactions), and then waits until the
        CSMS has gone quiet (StationConnection.wait_until_quiet). Cancelling the task right away would leave a
        request that the CSMS sends right after the station's last message unanswered, and a CSMS that waits for that
        answer holds back its requests to the station's next connection, in the next test."""
        connection = getattr(self, '_connection', None)
        if isinstance(connection, StationConnection):
            if connection.open and not message_loop.done():
                await connection.end_open_transactions()
            await connection.wait_until_quiet(message_loop)
        message_loop.cancel()


# The station settings of each security profile (step 3 of CSMS_SETUP.md).
_STATION_SETTINGS_BY_PROFILE = {
    1: ('CP201_SP1', 'CP16_SP1', 'CP21_SP1'),
    2: ('CP201_SP2', 'CP16_SP2', 'CP21_SP2'),
    3: ('CP201_SP3', 'CP16_SP3', 'CP21_SP3'),
}


def csms_address(security_profile=None):
    """The WebSocket URL of the CSMS for a security profile: CSMS_ADDRESS_SP1, CSMS_ADDRESS_SP2 or CSMS_ADDRESS_SP3,
    or CSMS_ADDRESS when that one is not set or there is no profile. A CSMS that serves every security profile at
    one address leaves them unset; one with an address per profile, a port each for example, sets them."""
    if security_profile is not None:
        address = os.environ.get(f'CSMS_ADDRESS_SP{security_profile}')
        if address:
            return address
    return os.environ['CSMS_ADDRESS']


def station_security_profile(station):
    """The security profile that a test station is registered with, by its station setting, or None for a station
    ID that is not one of them."""
    for profile, settings in _STATION_SETTINGS_BY_PROFILE.items():
        if station in [os.environ.get(setting) for setting in settings]:
            return profile
    return None


def station_url(station, security_profile=None):
    """The URL that a test station connects to: the CSMS address of the security profile it connects with
    (csms_address), then its station ID. That is the profile the station is registered with, unless the test
    connects with another one: a test that upgrades the station to security profile 3, for example."""
    if security_profile is None:
        security_profile = station_security_profile(station)
    return f'{csms_address(security_profile)}/{station}'


# The TLS 1.2 cipher suites that a CSMS supports at least for security profiles 2 and 3 (OCPP 2.0.1 A00.FR.318 and
# A00.FR.421, the 1.6 security whitepaper A00.FR.317 and A00.FR.421), by their OpenSSL names. The two ECDHE_ECDSA
# suites need an EC server certificate, the two TLS_RSA suites an RSA one: "The CSMS will have to provide 2
# different certificates to support both cipher suites."
REQUIRED_TLS12_CIPHERS = (
    'ECDHE-ECDSA-AES128-GCM-SHA256',  # TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256
    'ECDHE-ECDSA-AES256-GCM-SHA384',  # TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384
    'AES128-GCM-SHA256',              # TLS_RSA_WITH_AES_128_GCM_SHA256
    'AES256-GCM-SHA384',              # TLS_RSA_WITH_AES_256_GCM_SHA384
)
RSA_CIPHER_SUITES = ('AES128-GCM-SHA256', 'AES256-GCM-SHA384')


def csms_rsa_address(security_profile):
    """The WebSocket URL at which the CSMS serves its RSA server certificate for security profile 2 or 3:
    CSMS_ADDRESS_SP2_RSA or CSMS_ADDRESS_SP3_RSA, or the address of the profile (csms_address) when that one is not
    set. A CSMS that serves its EC and RSA certificates at one address leaves them unset; one that serves each at an
    address of its own, a port each for example, sets them."""
    return os.environ.get(f'CSMS_ADDRESS_SP{security_profile}_RSA') or csms_address(security_profile)


def cipher_suite_endpoint(security_profile, cipher):
    """The host and port at which a TLS handshake with one of the REQUIRED_TLS12_CIPHERS reaches the CSMS, for
    security profile 2 or 3: those of csms_rsa_address for a TLS_RSA suite, and of csms_address for an ECDHE_ECDSA
    suite."""
    address = csms_rsa_address(security_profile) if cipher in RSA_CIPHER_SUITES else csms_address(security_profile)
    endpoint = urlparse(address)
    return endpoint.hostname, endpoint.port or 443


async def connect_station(uri, attempts=None, **kwargs):
    """Opens a test station's WebSocket connection to the CSMS: websockets.connect(uri, **kwargs), with a
    StationConnection unless kwargs name another protocol class (create_protocol).

    When the CSMS refuses the opening handshake, the station tries again, as a Charging Station reconnects (OCPP 2.0.1
    Part 4, 5.4): after an increasing back-off with a random part, CSMS_CONNECT_BACKOFF seconds the first time and
    twice as long after every attempt, at most `attempts` times in all (default CSMS_CONNECT_ATTEMPTS). A test that
    checks that the CSMS refuses the connection passes attempts=1. A TLS error is not retried.

    close_station_connections() closes the connection at the end of the test."""
    attempts = int(os.environ.get('CSMS_CONNECT_ATTEMPTS', '4')) if attempts is None else attempts
    backoff = float(os.environ.get('CSMS_CONNECT_BACKOFF', '0.5'))
    kwargs.setdefault('create_protocol', StationConnection)
    for attempt in range(1, attempts + 1):
        try:
            connection = await websockets.connect(uri, **kwargs)
        except InvalidHandshake as error:
            if attempt == attempts:
                raise
            wait = backoff + random.uniform(0, backoff / 2)
            logging.info(f"The CSMS refused the connection to {uri} ({error}); trying again in {wait:.1f} s")
            await asyncio.sleep(wait)
            backoff *= 2
        else:
            _station_connections.append(connection)
            return connection


async def close_station_connection(connection):
    """Closes a station's connection at the end of a test. A test that failed before its end has not ended the
    transactions it started: they are ended first, while its station may still be answering, and the CSMS gets a
    moment to go quiet. The fixtures that open a connection for a test close it with this; their teardown comes
    before that of the autouse fixture that calls close_station_connections()."""
    try:
        if (isinstance(connection, StationConnection) and connection.open
                and _open_transactions.get(connection.station_id)):
            await connection.end_open_transactions(timeout=2)
            await connection.wait_until_quiet(None, max_wait=2)
        await connection.close()
    except Exception as error:
        logging.warning(f"Closing a station connection failed: {error!r}")


async def close_station_connections():
    """Closes the connections that connect_station() opened (close_station_connection). An autouse fixture of each
    suite calls it at the end of every test, so that a failed test does not leave its station connected, or its
    transactions running, for the next one."""
    while _station_connections:
        await close_station_connection(_station_connections.pop())
    _open_transactions.clear()


async def finish_manual_action(task, timeout=None):
    """Waits until the trigger API call that a test started as a task, its Manual Action, has returned.

    The CSMS answers the call once the station has answered the request it sent, so the exchange is then complete
    and the test may stop the station. Cancelling the task instead does not stop the HTTP call, and a test that then
    stops its station can leave the request unanswered: the CSMS waits for the answer, and pytest waits for the call
    when it closes the event loop. The request has arrived, so a call that fails or does not return within `timeout`
    (default CSMS_ACTION_TIMEOUT) is only logged, as in the 2.1 suite."""
    timeout = int(os.environ.get('CSMS_ACTION_TIMEOUT', '30')) if timeout is None else timeout
    try:
        return await asyncio.wait_for(task, timeout)
    except asyncio.TimeoutError:
        logging.warning(f"The trigger API call did not return within {timeout} s after the request arrived")
    except Exception as error:
        logging.warning(f"The trigger API call failed after the request arrived: {error!r}")


def iso_timestamp(moment):
    """moment as an OCPP dateTime: in UTC with the designator Z, and with milliseconds. OCPP 2.0.1 allows at
    most three decimal places and recommends UTC with Z (Part 2, dateTime). A naive moment is local time."""
    return moment.astimezone(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def now_iso(offset=timedelta()):
    """The current time plus offset, as an OCPP dateTime (iso_timestamp)."""
    return iso_timestamp(datetime.now(timezone.utc) + offset)

def generate_transaction_id():
    return str(uuid.uuid4())

_last_local_list_version = 0

def new_local_list_version():
    """A local authorization list version higher than any this function gave before, in this run or an earlier
    one: the seconds since 1970, which fit a 32-bit integer until 2038. The test cases leave the version to the CSMS
    ("versionNumber <Bigger than 0>"), and a CSMS may refuse to send a list whose version is not higher than that
    of the station's list: the Charging Station would reject it as a Differential update (D01.FR.19)."""
    global _last_local_list_version
    _last_local_list_version = max(int(datetime.now(timezone.utc).timestamp()), _last_local_list_version + 1)
    return _last_local_list_version
