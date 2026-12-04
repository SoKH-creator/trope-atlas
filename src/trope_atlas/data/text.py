import unicodedata


def search_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())
