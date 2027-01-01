"""Drive cache and ask size limits — edit here; redeploy and re-cache on the Pi."""

# Max UTF-8 bytes stored in the singleton Drive text cache after extract.
MAX_EXPORT_BYTES = 8_388_608

# Max PDF binary downloaded from Drive before pypdf extraction.
MAX_PDF_DOWNLOAD_BYTES = 25_000_000

# Map steps when answering from a large cached file (each step is a separate LLM call).
ASK_MAX_CHUNKS = 24
