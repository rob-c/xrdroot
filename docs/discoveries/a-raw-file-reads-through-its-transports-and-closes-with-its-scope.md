# A raw file reads through its transports and closes with its scope

`ROOT::Internal::RRawFile` is the byte-offset and line reader under RNTuple and the data sources. In xrdroot the local base reader opens its handle lazily with `open`, HTTP(S) and Davix readers sit on `xrdroot.remote.WebFile`, and `root://` readers sit on `xrdclient`'s `open_url(...).file`. `RRawFile::Create` picks the class from the URL scheme, and an unknown scheme raises `RException("Unsupported transport protocol: …")`.

## What the reader must get right

Range reads are clamped to the reported file size, because a server answers HTTP 416 for a request that begins at or beyond the end; the block loop also stops when a short block reaches EOF. `Readln` decides `kAuto`'s line break from the first line alone (`\n` is Unix, a trailing `\r` is Windows) and then scans in 128-byte chunks. Taking `&buffer[0]` makes a `char` array a buffer in pycxx so a translated `ReadV` can write through the pointer. Raw-file readers are listed in the translator's guards, so a C++ scope destroys and closes them before process shutdown.

```mermaid
flowchart LR
    A[RRawFile.Create URL] -->|file| B[RRawFileUnix]
    A -->|http or https| C[RRawFileCurl or RRawFileDavix]
    A -->|root or roots| D[RRawFileNetXNG]
    C --> E[WebFile range reads]
    D --> F[xrdclient File.pread]
    B --> G[open rb]
```

## Curl, S3 and the socket's character cell

`TCurlFile` is a `TWebFile` subclass that reads through the same transport, reports `TCurlFile::TCurlFile` and `TCurlFile::Init` errors when the URL cannot be read, and copies through `TFile::Cp`. `ROOT::Internal::RRawFileCurl` owns an `RCurlConnection`; `SetCredentialsFromEnvironment()` reads `S3_ACCESS_KEY`, `S3_SECRET_KEY` and `S3_REGION` (warning at `[ROOT.HTTPClient]` when the secret is missing), and `WebFile` asks the connection to sign every HEAD and GET request with AWS SigV4. A translated macro's `char c` reaches `TSocket::RecvRaw` as a `Cell`, so `_bytes_into` writes through its `.value` rather than asking for a memoryview.

The inv7 `rawfile_curl`, `RRawFileDavix` and `RRawFileNetXNG` gtests pass against real servers, and the local and loopback tests in `tests/test_pyroot_ntuple_rawfile.py` cover every branch of the readers and the shared C-buffer helpers.
