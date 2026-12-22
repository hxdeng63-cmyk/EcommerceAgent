"""Offline controls for a synthetic prepared multipart request."""

import socket
import unittest
from unittest.mock import patch

import requests
import requests.models as request_models

ORIGIN = "https://fixture.invalid"
BOUNDARY = "c06-fixed-boundary-7f3a"

EXIT_OK = 0
EXIT_BODY_UNCERTIFIABLE = 2
EXIT_HEADER_MISMATCH = 3
EXIT_MEASURED_EXCEEDS_MAX = 4

REASON_OK = "CERTIFIED_WITHIN_MAXIMUM"
REASON_EXCEEDS = "MEASURED_EXCEEDS_MAXIMUM"
REASON_HEADER = "CONTENT_LENGTH_MISMATCH"
REASON_UNCERTIFIABLE = "BODY_SIZE_UNCERTIFIABLE"
REASON_HEADER_MISSING = "CONTENT_LENGTH_MISSING"

LABEL_TEXT = "caf\u00e9-\u03bc"
LABEL_BYTES = LABEL_TEXT.encode("utf-8")
BINARY_PAYLOAD = b"fixture\x00bytes-" + "caf\u00e9".encode("utf-8")

BOUNDARY_LINE = f"--{BOUNDARY}\r\n".encode("ascii")
EXPECTED_BODY = (
    BOUNDARY_LINE
    + b'Content-Disposition: form-data; name="label"\r\n\r\n'
    + LABEL_BYTES
    + b"\r\n"
    + BOUNDARY_LINE
    + b'Content-Disposition: form-data; name="blob"; filename="fixture.bin"\r\n'
    + b"Content-Type: application/octet-stream\r\n\r\n"
    + BINARY_PAYLOAD
    + b"\r\n"
    + f"--{BOUNDARY}--\r\n".encode("ascii")
)


def certify(prepared: requests.PreparedRequest, maximum_bytes: int) -> tuple[bool, int, str, int | None]:
    body = prepared.body
    if not isinstance(body, (bytes, bytearray)):
        return False, EXIT_BODY_UNCERTIFIABLE, REASON_UNCERTIFIABLE, None

    measured = len(body)
    raw_header = prepared.headers.get("Content-Length")
    if raw_header is None:
        return False, EXIT_BODY_UNCERTIFIABLE, REASON_HEADER_MISSING, measured

    try:
        declared = int(raw_header)
    except ValueError:
        return False, EXIT_HEADER_MISMATCH, REASON_HEADER, measured

    if declared != measured:
        return False, EXIT_HEADER_MISMATCH, REASON_HEADER, measured
    if measured > maximum_bytes:
        return False, EXIT_MEASURED_EXCEEDS_MAX, REASON_EXCEEDS, measured
    return True, EXIT_OK, REASON_OK, measured


def stream_chunks():
    yield b"fictional-stream-\xc3\xa9"


class PreparedMultipartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        network_patches = (
            patch.object(
                socket,
                "socket",
                side_effect=AssertionError("network access blocked"),
            ),
            patch.object(
                socket,
                "create_connection",
                side_effect=AssertionError("network access blocked"),
            ),
        )
        for network_patch in network_patches:
            network_patch.start()
            cls.addClassCleanup(network_patch.stop)

        original = request_models.encode_multipart_formdata
        with patch.object(
            request_models,
            "encode_multipart_formdata",
            side_effect=lambda fields, boundary=None: original(fields, boundary=BOUNDARY),
        ):
            request = requests.Request(
                "POST",
                f"{ORIGIN}/upload",
                data={"label": LABEL_TEXT},
                files={
                    "blob": (
                        "fixture.bin",
                        BINARY_PAYLOAD,
                        "application/octet-stream",
                    )
                },
            )
            cls.prepared = request.prepare()

    def test_verifiable_zero_network_guard_is_active(self):
        with self.assertRaisesRegex(AssertionError, "network access blocked"):
            socket.socket()
        with self.assertRaisesRegex(AssertionError, "network access blocked"):
            socket.create_connection(("fixture.invalid", 443))

    def test_fixed_boundary_matches_independent_273_byte_body(self):
        body = self.prepared.body
        self.assertEqual(self.prepared.url, f"{ORIGIN}/upload")
        self.assertEqual(
            self.prepared.headers["Content-Type"],
            f"multipart/form-data; boundary={BOUNDARY}",
        )
        self.assertIsInstance(body, bytes)
        self.assertEqual(body, EXPECTED_BODY)
        self.assertIn(LABEL_BYTES, body)
        self.assertIn(b"\x00", body)
        self.assertEqual(len(body), 273)
        self.assertEqual(self.prepared.headers["Content-Length"], "273")

    def test_same_prepared_object_refused_at_272_and_accepted_at_273_274(self):
        prepared = self.prepared
        self.assertEqual(
            certify(prepared, 272),
            (False, EXIT_MEASURED_EXCEEDS_MAX, REASON_EXCEEDS, 273),
        )
        self.assertEqual(
            certify(prepared, 273),
            (True, EXIT_OK, REASON_OK, 273),
        )
        self.assertEqual(
            certify(prepared, 274),
            (True, EXIT_OK, REASON_OK, 273),
        )

    def test_wrong_content_length_is_rejected(self):
        mismatched = self.prepared.copy()
        mismatched.headers["Content-Length"] = str(len(EXPECTED_BODY) + 1)
        self.assertEqual(
            certify(mismatched, 274),
            (False, EXIT_HEADER_MISMATCH, REASON_HEADER, 273),
        )
        self.assertEqual(mismatched.headers["Content-Length"], "274")
        self.assertEqual(self.prepared.headers["Content-Length"], "273")

    def test_streaming_body_without_known_length_is_rejected(self):
        stream = requests.PreparedRequest()
        stream.prepare(
            method="POST",
            url=f"{ORIGIN}/stream",
            data=stream_chunks(),
        )
        self.assertEqual(stream.url, f"{ORIGIN}/stream")
        self.assertIsNone(stream.headers.get("Content-Length"))
        self.assertEqual(stream.headers.get("Transfer-Encoding"), "chunked")
        self.assertEqual(
            certify(stream, 1_000_000),
            (False, EXIT_BODY_UNCERTIFIABLE, REASON_UNCERTIFIABLE, None),
        )


if __name__ == "__main__":
    unittest.main()
