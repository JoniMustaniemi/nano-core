from __future__ import annotations

from typing import Literal

from googleapiclient.errors import HttpError

from app.config import get_settings
from app.integrations.google_drive.auth import GoogleDriveAuthenticationError
from app.integrations.google_drive.client import (
    GoogleDriveAccessError,
    GoogleDriveBinaryNotSupportedError,
    GoogleDriveNotFoundError,
)
from app.integrations.google_drive.context_store import DriveCacheMissingError
from app.integrations.google_drive.ids import GoogleDriveIdError
from app.integrations.google_drive.text_files import GoogleDriveWriteError

CopyKey = Literal[
    "llm_failure",
    "no_answer_in_file",
    "no_relevant_info",
    "no_cache",
    "invalid_file_url",
    "invalid_reference_help",
    "auth",
    "not_found",
    "access_denied",
    "binary_unsupported",
    "pdf_unreadable",
    "drive_write_denied",
    "api_failed",
]

_MESSAGES: dict[str, dict[CopyKey, str]] = {
    "en": {
        "llm_failure": (
            "The language model could not complete this request. "
            "The file may be too large for one pass, or the model is busy. Try again shortly."
        ),
        "no_answer_in_file": (
            "I could not find anything in the file text that answers that question."
        ),
        "no_relevant_info": "I could not find relevant information in the file.",
        "no_cache": "No Drive file cached. Select a file first.",
        "invalid_file_url": (
            "Could not parse a Google Drive file ID from that URL. "
            "Use a direct file link like https://drive.google.com/file/d/{id}/view or a file ID."
        ),
        "invalid_reference_help": (
            "That link is not a readable Google Drive file. "
            "Use a file/d/ link, a Docs/Sheets edit URL, or paste the file ID."
        ),
        "auth": (
            "Google is not authorized on this device. Run `nano-core auth-google` to connect Drive."
        ),
        "not_found": (
            "That Google Drive file was not found, or it is not shared with the "
            "Google account on this device. Open sharing and add that account, or "
            "use a direct file link the account can open."
        ),
        "access_denied": (
            "Google Drive denied access to that file. Check sharing and authorization."
        ),
        "binary_unsupported": (
            "That file type is not supported. Only text-like files can be read."
        ),
        "pdf_unreadable": (
            "Could not read text from this PDF. It may be scanned or image-only, or PDF support "
            "may be missing on the Pi (`pip install -e .` in nano-core)."
        ),
        "drive_write_denied": (
            "Could not save the extracted text file on Drive. Run `nano-core auth-google` again "
            "to grant write access for PDF text exports."
        ),
        "api_failed": "Google Drive API request failed.",
    },
    "fi": {
        "llm_failure": (
            "Kielimalli ei saanut pyyntöä valmiiksi. "
            "Tiedosto voi olla liian suuri yhdellä kerralla, tai malli on varattu. Yritä hetken päästä uudelleen."
        ),
        "no_answer_in_file": ("En löytänyt tiedoston tekstistä mitään, mikä vastaisi kysymykseen."),
        "no_relevant_info": "En löytänyt tiedostosta relevanttia tietoa.",
        "no_cache": "Drive-tiedostoa ei ole välimuistissa. Valitse tiedosto ensin.",
        "invalid_file_url": (
            "Google Drive -tiedoston tunnistetta ei voitu tulkita tuosta URL-osoitteesta. "
            "Käytä suoraa tiedostolinkkiä, esim. https://drive.google.com/file/d/{id}/view, tai tiedoston ID:tä."
        ),
        "invalid_reference_help": (
            "Linkki ei ole luettava Google Drive -tiedosto. "
            "Käytä file/d/-linkkiä, Docs/Sheets-muokkaus-URL:ää tai liitä tiedoston ID."
        ),
        "auth": (
            "Googlea ei ole valtuutettu tässä laitteessa. "
            "Yhdistä Drive ajamalla `nano-core auth-google`."
        ),
        "not_found": (
            "Google Drive -tiedostoa ei löytynyt tai sitä ei ole jaettu tämän laitteen "
            "Google-tilille. Tarkista jakaminen tai käytä linkkiä, jonka tili voi avata."
        ),
        "access_denied": ("Google Drive eväsi pääsyn tiedostoon. Tarkista jakaminen ja valtuutus."),
        "binary_unsupported": ("Tiedostotyyppiä ei tueta. Vain tekstimäisiä tiedostoja voi lukea."),
        "pdf_unreadable": (
            "PDF:stä ei saatu tekstiä. Se voi olla skannaus tai vain kuvia, tai Pi:llä voi "
            "puuttua PDF-tuki (nano-core: pip install -e .)."
        ),
        "drive_write_denied": (
            "Tekstitiedostoa ei voitu tallentaa Driveen. Aja `nano-core auth-google` uudelleen, "
            "jotta Nano voi tallentaa PDF:stä puretun tekstin."
        ),
        "api_failed": "Google Drive -rajapintapyyntö epäonnistui.",
    },
}


def drive_locale() -> Literal["fi", "en"]:
    return get_settings().google_drive_locale


def drive_user_text(key: CopyKey) -> str:
    locale = drive_locale()
    table = _MESSAGES.get(locale) or _MESSAGES["en"]
    return table[key]


def drive_http_detail(exc: BaseException) -> str:
    """Map Drive-related exceptions to localized user-facing text."""
    from app.assistant.flows.drive_ask import DriveAskLlmError

    if isinstance(exc, DriveAskLlmError):
        return drive_user_text("llm_failure")
    if isinstance(exc, DriveCacheMissingError):
        return drive_user_text("no_cache")
    if isinstance(exc, GoogleDriveAuthenticationError):
        return drive_user_text("auth")
    if isinstance(exc, GoogleDriveNotFoundError):
        return drive_user_text("not_found")
    if isinstance(exc, GoogleDriveWriteError):
        return drive_user_text("drive_write_denied")
    if isinstance(exc, GoogleDriveAccessError):
        return drive_user_text("access_denied")
    if isinstance(exc, GoogleDriveBinaryNotSupportedError):
        detail = str(exc).strip()
        lowered = detail.casefold()
        if detail and (
            "pdf" in lowered
            or "pypdf" in lowered
            or "extractable text" in lowered
            or "skannaus" in lowered
        ):
            return detail
        return drive_user_text("binary_unsupported")
    if isinstance(exc, GoogleDriveIdError):
        return drive_user_text("invalid_file_url")
    if isinstance(exc, HttpError):
        return drive_user_text("api_failed")
    raise exc
