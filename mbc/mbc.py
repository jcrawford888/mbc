#!/usr/bin/python3

"""
Modernized Beale Cipher

This encryption mechanism uses a url link from any website and converts the page to text to use as a 'book'
The message is then encoded as offsets into the converted text.
When used with the corresponding decryption routine and url the book will be converted the same way and the offsets can
be used to convert the cipher back to the original message (clear text).
Prior to using the technique the two parties should agree on a method to determine the book (url) to use.  e.g.) send
a hint in an email such as 'I saw a great article on cats yesterday'. Recipient can find news articles from yesterday
about cats and try each link until the message decodes.  Probably send the hint by a different delivery method. e.g.)
email the ciphertext and 'text' the hint.
"""

import json
import os
import pickle
import random
import struct

import html2text
import requests

# Legacy magic number (pickle format)
MAGIC = 0x1

# New binary format constants
MBC2_HEADER = b"MBC2"
MBC2_VERSION = 1

# Encryption methods
# FAST - all characters lower cased
# FLEX - attempts to find a capital Letter in book, otherwise uses lower case. (default)
# STRICT - Match the message exactly, fails if can't find capitals
METHOD_FAST = 1
METHOD_FLEX = 2
METHOD_STRICT = 3


def encrypts(message=None, url=None, method=METHOD_FLEX):
    """
    Encrypt the message string specified in the parameters. Use the contents of the url as the 'book' for
    encrypting the contents. NOTE: html tags are removed from the book contents and all text is lower-cased.

    :param message: parameter containing the message to encrypt
    :param url: the url pointing to a page of text that will be used as the 'book'
    :param method: encryption method
    :return: array of integer offsets into the 'book'
    """

    if not message:
        raise ValueError("Missing message to encrypt")

    if not url:
        raise ValueError("Missing url")

    try:
        book = _prepare_book(url, method)
    except Exception:
        raise

    def _encode_char(ch, book, offsetmap):
        # Collect all offsets for this character that are not yet used.
        # Choosing from valid offsets directly avoids random retry failures.
        candidates = [i for i, c in enumerate(book) if c == ch and i not in offsetmap]
        if not candidates:
            return -1

        return random.choice(candidates)

    offsetmap = {}
    offsets = []
    for ch in message:
        if method == METHOD_FAST:
            ch = ch.lower()

        bk_offset = _encode_char(ch, book, offsetmap)
        if bk_offset < 0 and method == METHOD_FLEX:
            # try again with lower cased char
            bk_offset = _encode_char(ch.lower(), book, offsetmap)

        if bk_offset < 0:
            raise ValueError(
                f"Could not find a character in the book to encode the message character '{ch}'."
            )

        offsetmap[bk_offset] = 1
        offsets.append(bk_offset)

    return offsets


def encrypt(infilename=None, url=None, method=METHOD_FLEX):
    """
    Encrypt the contents of the file specified in the parameters. Use the contents of the url as the 'book' for
    encrypting the contents. NOTE: html tags are removed from the book contents and all text is lower-cased.

    :param infilename: file containing the message to encrypt
    :param url: the url pointing to a page of text that will be used as the 'book'
    :param method: encryption method
    :return: array of integer offsets into the 'book'
    """
    if not url:
        raise ValueError("Missing url")

    if not infilename:
        raise ValueError("Missing input file")

    fh = open(infilename, "r")
    lines = []
    for line in fh:
        lines.append(line)

    fh.close()

    message = " ".join(lines)

    return encrypts(message, url, method)


def decrypts(cipher_arr=None, url=None, method=METHOD_FLEX):
    """
    Decrypt an array of cipher offsets that has been encoded using mbc.

    :param cipher_arr: The cipher array encrypted using the encryption routine
    :param url: same url as used by the encryption routine
    :param method: encryption method
    :return: string containing the decrypted message
    """
    if not url:
        raise ValueError("Missing url")

    if not cipher_arr:
        raise ValueError("Missing cipher array")

    try:
        book = _prepare_book(url, method)
    except Exception:
        raise

    if len(book) == 0:
        raise ValueError("Book is empty")

    message_arr = []
    for offset in cipher_arr:

        if offset >= len(book) or offset < 0:
            raise ValueError(f"Bad offset ({offset}).  Out of bounds for this book")

        message_arr.append(book[offset])

    message = "".join(message_arr)

    return message


def decrypt(infilename=None, url=None):
    """
    Decrypt a file that has been encoded using mbc.

    :param infilename: The cipher text file encrypted using the encryption routine
    :param url: same url as used by the encryption routine
    :return: string containing the decrypted message
    """
    if not url:
        raise ValueError("Missing url")

    if not infilename:
        raise ValueError("Missing input file")

    if not os.path.isfile(infilename):
        raise ValueError(f"Unable to open file: {infilename}")

    with open(infilename, "rb") as fh:
        first4 = fh.read(4)

        if first4 == MBC2_HEADER:
            method, cipher_arr = _read_v2_payload(fh)
        else:
            # Legacy pickle format starts with pickled string "mbc".
            fh.seek(0)
            method, cipher_arr = _read_legacy_payload(fh)

    return decrypts(cipher_arr, url, method)


def _read_legacy_payload(fh):
    header = pickle.load(fh)
    if not header or header != "mbc":
        raise ValueError("Invalid mbc cipher file")

    # We may use this later if we have different versions of the output format
    magicnum = pickle.load(fh)

    if magicnum != MAGIC:
        raise ValueError("Bad Magic Number")

    # Get the encryption method used to encrypt the file
    method = pickle.load(fh)

    # load the cipher text offsets
    cipher_arr = pickle.load(fh)

    return method, cipher_arr


def _read_v2_payload(fh):
    version_raw = fh.read(1)
    if len(version_raw) != 1:
        raise ValueError("Invalid mbc v2 file (missing version)")

    version = version_raw[0]
    if version != MBC2_VERSION:
        raise ValueError(f"Unsupported mbc v2 version: {version}")

    header_len_raw = fh.read(2)
    if len(header_len_raw) != 2:
        raise ValueError("Invalid mbc v2 file (missing header length)")

    header_len = struct.unpack(">H", header_len_raw)[0]
    header_bytes = fh.read(header_len)
    if len(header_bytes) != header_len:
        raise ValueError("Invalid mbc v2 file (truncated header)")

    header = json.loads(header_bytes.decode("utf-8"))

    payload_len_raw = fh.read(4)
    if len(payload_len_raw) != 4:
        raise ValueError("Invalid mbc v2 file (missing payload length)")

    payload_len = struct.unpack(">I", payload_len_raw)[0]
    payload = fh.read(payload_len)
    if len(payload) != payload_len:
        raise ValueError("Invalid mbc v2 file (truncated payload)")

    cipher_arr = _decode_varints(payload)

    method = header.get("method")
    if method not in (METHOD_FAST, METHOD_FLEX, METHOD_STRICT):
        raise ValueError("Invalid mbc v2 file (bad method)")

    return method, cipher_arr


def _prepare_book(url_link, method=METHOD_FLEX):
    # try to get the data from the url

    raw = requests.get(url_link, timeout=15)
    raw.raise_for_status()

    handler = html2text.HTML2Text()
    handler.ignore_images = True
    handler.ignore_links = True
    handler.ignore_tables = True

    # extract the text from the url (e.g. 'book')
    if method == METHOD_FAST:
        clean = handler.handle(raw.text).lower()
    else:
        clean = handler.handle(raw.text)

    return clean


def _encode_varints(values):
    out = bytearray()
    for value in values:
        if value < 0:
            raise ValueError("Offsets must be non-negative")

        v = value
        while True:
            byte = v & 0x7F
            v >>= 7
            if v:
                out.append(byte | 0x80)
            else:
                out.append(byte)
                break
    return bytes(out)


def _decode_varints(payload):
    values = []
    i = 0
    n = len(payload)

    while i < n:
        shift = 0
        value = 0
        while True:
            if i >= n:
                raise ValueError("Invalid varint payload")
            byte = payload[i]
            i += 1
            value |= (byte & 0x7F) << shift
            if (byte & 0x80) == 0:
                break
            shift += 7
            if shift > 63:
                raise ValueError("Invalid varint (too large)")
        values.append(value)

    return values


def write(outfile, data, method=METHOD_FLEX):
    """
    Routine to write out the encrypted data to a file.

    v2 format layout:
      - 4 bytes: b"MBC2"
      - 1 byte: version
      - 2 bytes: JSON header length (big-endian)
      - N bytes: JSON header (currently includes method)
      - 4 bytes: payload length (big-endian)
      - N bytes: varint-encoded offsets

    :param outfile: the name of the file to write the encrypted contents into
    :param data: array of offsets to write (encrypted message)
    :param method: algorithm identifier (e.g fast, flex, strict)
    :return: None
    """

    if os.path.isfile(outfile):
        raise ValueError(f"File {outfile} already exists. aborting.")

    header = {"method": method}
    header_bytes = json.dumps(header, separators=(",", ":")).encode("utf-8")
    payload = _encode_varints(data)

    with open(outfile, "wb") as fh:
        fh.write(MBC2_HEADER)
        fh.write(bytes([MBC2_VERSION]))
        fh.write(struct.pack(">H", len(header_bytes)))
        fh.write(header_bytes)
        fh.write(struct.pack(">I", len(payload)))
        fh.write(payload)
