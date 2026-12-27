"""Certificates over Windows' TLS, on a throwaway Windows machine such as a CI
runner. It adds a root certificate to that machine and removes it at the end, so
it refuses to run anywhere else.
Usage: python tests/https.py <folder with the programs> <folder with the files>"""
import http.server
import os
import pathlib
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time

if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("This changes the certificates that the machine trusts. It only runs on a CI runner.")
PROGRAMS, FILES = (pathlib.Path(p).resolve() for p in sys.argv[1:3])
WORK = pathlib.Path(tempfile.mkdtemp())
OPENSSL = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
LISTS_PORT, OCSP_PORT, CLOSED_PORT = 8901, 8902, 8903
# TEST-NET-3: addresses that lead nowhere, so packets to them get no answer.
NOWHERE = "203.0.113.1"
TRUSTED = []


def openssl(*args):
    result = subprocess.run([OPENSSL, *args], cwd=WORK, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert result.returncode == 0, f"openssl {' '.join(args)}\n{result.stdout}"


def authority(name):
    (WORK / name).mkdir()
    (WORK / name / "index.txt").write_text("")
    (WORK / name / "serial").write_text("1000\n")
    (WORK / name / "crlnumber").write_text("1000\n")
    (WORK / f"{name}.cnf").write_text(f"""[ca]
default_ca = d
[d]
database = {name}/index.txt
serial = {name}/serial
crlnumber = {name}/crlnumber
new_certs_dir = {name}
certificate = {name}.pem
private_key = {name}.key
default_md = sha256
default_days = 30
default_crl_days = 30
policy = p
unique_subject = no
[p]
commonName = supplied
[req]
distinguished_name = n
x509_extensions = root
[n]
[root]
basicConstraints = critical,CA:TRUE
keyUsage = critical,keyCertSign,cRLSign,digitalSignature
subjectKeyIdentifier = hash
""")
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", f"/CN=Anime DL test {name}",
            "-config", f"{name}.cnf", "-keyout", f"{name}.key", "-out", f"{name}.pem")


def certificate(name, trusted=True, host="localhost", crl=None, ocsp=None, expired=False):
    """A server's certificate, from an authority of its own. Windows keeps an
    authority's revocation list, so with a shared one only the first case would ask
    the server that this test is about."""
    ca = f"ca-{name}"
    authority(ca)
    if trusted:
        TRUSTED.append(ca)
    extensions = [f"subjectAltName=DNS:{host}", "extendedKeyUsage=serverAuth", "basicConstraints=CA:FALSE"]
    if crl:
        extensions.append(f"crlDistributionPoints=URI:{crl}")
    if ocsp:
        extensions.append(f"authorityInfoAccess=OCSP;URI:{ocsp}")
    (WORK / f"{name}.ext").write_text("\n".join(extensions))
    openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={host}", "-config", f"{ca}.cnf",
            "-keyout", f"{name}.key", "-out", f"{name}.csr")
    dates = ["-startdate", "20240101000000Z", "-enddate", "20240201000000Z"] if expired else []
    openssl("ca", "-batch", "-config", f"{ca}.cnf", "-in", f"{name}.csr", "-out", f"{name}.pem", "-notext", "-extfile", f"{name}.ext", *dates)


class Quiet(http.server.SimpleHTTPRequestHandler):
    folder = FILES
    asked = []

    def __init__(self, *args):
        super().__init__(*args, directory=self.folder)

    def log_message(self, *args):
        type(self).asked.append(self.path)


def serve(handler, port=0, cert=None):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    if cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(WORK / f"{cert}.pem", WORK / f"{cert}.key")
        # The handshake belongs into the connection's own thread.
        server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    server.handle_error = lambda *args: None
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


def ask(program, port):
    """As the app does: ffprobe reads the duration, ffmpeg a clip of the sound."""
    url = f"https://localhost:{port}/h264.mp4"
    args = {
        "ffprobe": ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "-rw_timeout", "20000000", url],
        "ffmpeg": ["-y", "-loglevel", "error", "-nostdin", "-user_agent", "test", "-rw_timeout", "20000000", "-i", url,
                   "-vn", "-ac", "1", "-ar", "11025", "-c:a", "pcm_s16le", "-t", "1", WORK / "clip.wav"],
    }[program]
    (WORK / "clip.wav").unlink(missing_ok=True)
    begin = time.monotonic()
    result = subprocess.run([PROGRAMS / f"{program}.exe", *args],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
    got = result.stdout.strip().startswith("6.") if program == "ffprobe" else (WORK / "clip.wav").exists() and (WORK / "clip.wav").stat().st_size > 20000
    return result.returncode == 0 and got, time.monotonic() - begin, result.stderr.strip()


LISTS = f"http://127.0.0.1:{LISTS_PORT}"
certificate("good", crl=f"{LISTS}/good.crl")
certificate("revoked", crl=f"{LISTS}/revoked.crl")
certificate("revoked-new", crl=f"{LISTS}/revoked-new.crl")
certificate("revoked-ocsp", ocsp=f"http://127.0.0.1:{OCSP_PORT}")
certificate("expired", crl=f"{LISTS}/expired.crl", expired=True)
certificate("untrusted", trusted=False, crl=f"{LISTS}/untrusted.crl")
certificate("wrong-host", host="example.test", crl=f"{LISTS}/wrong-host.crl")
certificate("refused", crl=f"http://127.0.0.1:{CLOSED_PORT}/ca.crl", ocsp=f"http://127.0.0.1:{CLOSED_PORT}")
certificate("dropped", crl=f"http://{NOWHERE}/ca.crl", ocsp=f"http://{NOWHERE}/ocsp")
certificate("unnamed")
(WORK / "lists").mkdir()
for name in ("revoked", "revoked-new", "revoked-ocsp"):
    openssl("ca", "-config", f"ca-{name}.cnf", "-revoke", f"{name}.pem")
for name in ("good", "revoked", "revoked-new", "expired", "untrusted", "wrong-host"):
    openssl("ca", "-gencrl", "-config", f"ca-{name}.cnf", "-out", f"{name}.crl.pem")
    openssl("crl", "-in", f"{name}.crl.pem", "-outform", "DER", "-out", f"lists/{name}.crl")


def ocsp_requests():
    return (WORK / "ocsp.log").read_text(errors="replace").count("OCSP Request Data")


class Lists(Quiet):
    folder = WORK / "lists"
    asked = []


serve(Lists, LISTS_PORT)
responder = subprocess.Popen([OPENSSL, "ocsp", "-port", str(OCSP_PORT), "-index", "ca-revoked-ocsp/index.txt", "-CA", "ca-revoked-ocsp.pem",
                              "-rsigner", "ca-revoked-ocsp.pem", "-rkey", "ca-revoked-ocsp.key", "-ndays", "1", "-text"],
                             cwd=WORK, stdout=(WORK / "ocsp.log").open("w"), stderr=subprocess.STDOUT)

# Windows gets the answers for these first, as when a browser or another program
# has been there. For the rest it has none, and nobody may ask for one.
KNOWN = ["good", "revoked", "revoked-ocsp"]
# None connects. Otherwise the text that says why not: any other failure would
# prove nothing. The app looks for these texts too (TLS_FAILURE in its
# src/main/lib/ffmpeg-stderr.ts).
REVOKED = "Creating security context failed (0x80092010)"
CASES = [("good", None), ("revoked", REVOKED), ("revoked-ocsp", REVOKED), ("revoked-new", None),
         ("expired", "Creating security context failed (0x80090328)"), ("untrusted", "Creating security context failed (0x80090325)"),
         ("wrong-host", "SNI or certificate check failed"), ("refused", None), ("dropped", None), ("unnamed", None)]
problems = []
try:
    for ca in TRUSTED:
        subprocess.run(["certutil", "-addstore", "Root", WORK / f"{ca}.pem"], check=True, stdout=subprocess.DEVNULL)
    for name in KNOWN:
        asked = subprocess.run(["certutil", "-urlfetch", "-verify", WORK / f"{name}.pem"], stdout=subprocess.PIPE, text=True).stdout
        print(f"{name}: Windows knows it as {'revoked' if re.search('REVOKED', asked) else 'not revoked'}")
    before, ocsp_before = len(Lists.asked), ocsp_requests()
    for name, reason in CASES:
        port = serve(Quiet, cert=name)
        # One skip detection: the duration, a clip of the start and one of the end.
        runs = [(program, *ask(program, port)) for program in ("ffprobe", "ffmpeg", "ffmpeg")]
        for program, connected, seconds, error in runs:
            good = connected if reason is None else not connected and reason in error
            print(f"{'ok    ' if good else 'FAILED'} {name}, {program}: {'connects' if connected else 'fails'} in {seconds:.1f} s"
                  + (f"\n         {error}" if error else ""))
            if not good:
                problems.append(f"{name}, {program}: should {'connect' if reason is None else 'fail with ' + reason}")
        total = sum(seconds for _, _, seconds, _ in runs)
        if total > 5:
            problems.append(f"{name}: {total:.1f} s for the three programs, so something was waited for")
finally:
    responder.kill()
    for ca in TRUSTED:
        subprocess.run(["certutil", "-delstore", "Root", f"Anime DL test {ca}"], check=False, stdout=subprocess.DEVNULL)
print("asked for lists before:", " ".join(Lists.asked[:before]), "and during the test:", " ".join(Lists.asked[before:]) or "none")
print(f"OCSP requests before: {ocsp_before}, and during the test: {ocsp_requests() - ocsp_before}")
# Without these the cases above would pass without having tested revocation.
for name in ("good", "revoked"):
    if f"/{name}.crl" not in Lists.asked[:before]:
        problems.append(f"{name}: Windows never got its revocation list")
if not ocsp_before:
    problems.append("revoked-ocsp: Windows never asked its OCSP server")
if Lists.asked[before:] or ocsp_requests() > ocsp_before:
    problems.append("a revocation server was asked")
sys.exit("\n".join(problems) or 0)
