"""Value makers of the technical classes: keys and tokens, passwords, private keys, user names, device and online
identifiers, short codes, profile links, IP addresses, URLs and host names.

Rules of this module:
- The value is the labelled string alone. An IP address is the address alone: the port, the prefix length, the zone and the
  brackets of IPv6 are syntax around it. Syntax that belongs to the value stays in it: the '@', '$' or 'u/' of a handle, the
  '#' keys of a code, the 'base64:' of a Laravel key.
- Layouts. In a field or a cell (Context.field, Context.cell) the text is the value and the cue is a field label that fits
  the format (_labels); a placed or short value stands behind that label ("PIN: 4827"). A home directory path stays whole
  there, because its field labels name the path: Made.value is the path and the login is its one labelled piece (Shown.whole).
  On the other layouts the text is the syntax of the format where it has one ("api_key = ...", "Authorization: Bearer ...",
  "ssh login@host", a connection string, a path, a link around a token) and the cue is the key or the command of that
  syntax; a code stands in a phrase of the language (CARRIERS); every other value stands alone with a field label as its cue.
- A syntax never holds an unlabelled value of a closed class. A host, a login of the person or a public URL inside it is a
  labelled piece of its own class (Made.parts). Service accounts (root, app), database names and ports have no label.
- Split spans: a device name with the name or the login of its owner (PERSON_NAME or USERNAME piece + HOSTNAME piece), and
  one piece per line of a key block.
- Agreement. What a person holds once (the login, each handle, each profile link, the device name) comes from common.owned,
  so every maker gives the same value for one person. The Basic header, the JWT, the RIO and the Wi-Fi QR code read the
  login, the password, the e-mail address, the phone number and the network name of the sheet (Context.values). An e-mail address that
  the sheet says in words is read as the address that it spells (contact.written_address).
  The logins of one document follow one convention ('mdupont' or 'marie.dupont'), as in the directory of one organisation
  (_shared: seeded by the organisation of the sheet, the document type, the country and the date).
  In a record set (Context.column is set) a person stands in one row: a handle, a profile link or a device name is then
  drawn for that row, so that it can be written like the first row of its column (_held). The Instagram link then reads the
  handle of its row from the sheet.
- One site (the lead's decision D26). A log, a configuration file and a program file show the systems of one site, and the writer
  must not fill their lines with "host=localhost user=-" or "${DB_HOST}". So on a sheet every private address of one block lies in
  one network of the site (_site_network; a CIDR value is that network), the servers of one document follow one naming pattern, one
  stage and one internal domain (_site), and every connection string and command names one of the few service accounts and databases
  of the site (file_names). file_names() is public: the sheet builder gives these names without a label (service accounts,
  databases, the names of the environment variables of the services) to the writer of such a file. A value that is made outside a
  sheet draws all of this for itself.
- Agreement with the document. Every domain, page, server, tenant and bucket of an organisation is made from the name of
  the organisation that the sheet holds (common.sheet_organisation, common.organisation_domain: the same in every maker
  module), so that a document shows one firm with its own domain. Without an organisation on the sheet it is the domain of
  the e-mail address of an organisation that the sheet holds, else of one pooled company that the person owns and that fits
  the domain of the document (common.companies_for). A further row of a record set draws that company for the row. A format
  whose value needs a company that the document does not have leaves the draw (_built); Unfit when no format is left. The
  name of a server holds a role of the systems of the domain (DOMAIN_SERVER_ROLES) and ends with a company domain only when
  the document has a company.
  A format stands only in the documents of the domains that hold it (FORMAT_DOMAINS: a shell prompt, a mail header, a link
  to a cloud store, a private profile, the host name of a cloud machine) and of the countries that have its product
  (FORMAT_COUNTRIES: Venmo and Cash App in the United States). The path of a record names a collection of the domain
  (RECORD_PATHS). Field labels are those that the sheet can show (common.labels_for: no word of another domain, the label
  style and the key language of the sheet); a label that is the name of an HTTP header or of a tool output stands in the
  files of a system only (LABEL_DOMAINS). In a file of a fixed syntax (D23: a directory export, a calendar file, a vCard)
  the label is the attribute or the property of the syntax ("uid", "URL": registry_finance.syntax_tags) and the format is
  one that the syntax holds (registry_finance.in_syntax). The session cookie of a browser stands in no configuration file
  (FORMAT_NOT_ON_LAYOUTS). Unfit when no format or no label fits.
- Age (MIN_AGES): a person below the youngest age of a value does not hold it (an account on a platform under 13, a login
  or a password under 6). The maker raises Unfit.
- Made.insert is set for a text of more than INSERT_LENGTH characters or of several lines, and for a password glued to '-p'.
- Check digits and checksums are real: Luhn (IMEI, ICCID), mod 97 (EID), the RIO key, Base58Check (WIF), BIP-39, CRC-24 (PGP
  armor), the CRC32 of a GitHub token, Cisco type 7, the groups of a BitLocker key, the GS1 digit of the GTIN of a UDI, the Bech32 checksum
  of an age identity. Keys and tokens have the shape of the vendor and a random body.
- Field labels: every type has a list in the pool (common.field_labels raises for a type without one). A country that the taxonomy gives
  to a type after the label run of the pool builder has no labels of the type yet: the type is not served there (_served). A label of the pool that names
  one product or one part of a value stands only over a format of that product or part (FORMAT_NAMES, in the words of the six languages):
  an unseal key label never over a Rails key, 'UDI-DI' never over a full UDI, the name of an otpauth URI never over the bare seed.
- Encoded secrets (change S11 of label space v2): a value takes the class of what it encodes when the field name tells it. The Base64 of
  login:password is a PASSWORD (basic_auth_encoded), also after 'Authorization: Basic'; the seed of a one-time-password generator, a master
  or unseal key and a private key on one line are PRIVATE_KEY; the client secret of an application is API_KEY_TOKEN. A client id, a
  fingerprint and a placeholder are never made.
- A minority of values comes from the reserved ranges: RFC 5737, 2001:db8::/32, 00-00-5E-00-53-xx, '.example'.
- Made.style names the way the value is written (_style_of): the shape of a value without letters ("999 999"), else the case of
  its letters and the signs between them. The signs of a secret are a part of its content: its style is the case alone.
  In a column of a record set (Context.column) the format and the field label are those of the first row, and the value
  is made again until it has the style of the first row (_value). Unfit when the person or the sheet has no such value.

BIP39_WORDS is the English word list of BIP-39 (github.com/bitcoin/bips, bip-0039/english.txt); the SHA-256 of
the file is 2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda (checked in the tests).
"""

from __future__ import annotations

import base64
import dataclasses
import datetime
import functools
import hashlib
import ipaddress
import json
import random
import re
import string
import urllib.parse
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from .. import taxonomy
from . import Context, Made, Part, Unfit, maker, pieces
from .common import (
    ORGANISATION_TLDS, ORGANISATION_TYPES, age_in_years, base58check, companies_for, english_labels, field_labels, in_groups, labels_for, latin, luhn_digit,
    organisation_domain, own_companies, owned, random_digits, sheet_organisation, token, uuid4,
)
from .contact import written_address
from .registry_finance import in_syntax, syntax_tags


LANGUAGES = tuple(taxonomy.LANGUAGE_COUNTRIES)
MIN_LENGTH = taxonomy.MIN_FREE_MATCH_LENGTH
DIGITS = string.digits
NONZERO = "123456789"
HEX = "0123456789abcdef"
UPPER_HEX = HEX.upper()
ALNUM = string.ascii_letters + string.digits
LOWER_ALNUM = string.ascii_lowercase + string.digits
UPPER_ALNUM = string.ascii_uppercase + string.digits
URL_SAFE = ALNUM + "-_"
BASE32 = string.ascii_uppercase + "234567"
BASE62 = string.digits + string.ascii_uppercase + string.ascii_lowercase
BECH32 = "QPZRY9X8GF2TVDW0S3JN54KHCE6MUA7L"  # in the order of the values 0 to 31
BECH32_GENERATOR = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)  # the constants of the Bech32 checksum (BIP-173)
DEVICE_CODE = "BCDFGHJKLMNPQRSTVWXZ"  # the letters of a device login code: no vowel, so that no word is spelled (RFC 8628, section 6.1)
PHP_SESSION = "0123456789abcdefghijklmnopqrstuv"  # PHP writes a session id with 5 bits per character
UNAMBIGUOUS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # gift card codes leave out 0, O, 1 and I
WINDOWS_KEY = "BCDFGHJKMPQRTVWXY2346789"  # the alphabet of Microsoft product keys
SYMBOLS = "!@#$%^&*-_=+?"
DJANGO_KEY = string.ascii_lowercase + string.digits + "!@#$%^&*(-_=+)"  # the alphabet of Django's get_random_secret_key
RIO_ORDER = string.ascii_uppercase + string.digits + "+"  # the order of the characters in the key of a French RIO
DASHES = "-" * 5  # the hyphens of a key block header, written this way so that secret scanners do not flag this file

RESERVED_SHARE = 0.3  # domains under the reserved '.example'
DOCUMENTATION_SHARE = 0.12  # IPv4 and MAC addresses from a documentation range
CUT_KEY_SHARE = 0.15  # PEM blocks pasted with their first lines only
IDN_SHARE = 0.15  # bare domains in the internationalised (punycode) form, where the name of the company holds a non-ASCII letter
CODE_LAYOUTS = frozenset({"code", "log", "diff", "markup"})  # layouts where a key name like 'device_id' is the usual label
CHOSEN_PASSWORD_SHARE = 0.3  # service passwords that a person chose (the others are random)
INSERT_LENGTH = 60  # a longer text is put into the document by code: a writer does not copy it exactly
COLUMN_TRIES = 120  # a further row of a column: how often a value is made again until it is written like the first row
TOTP_SEED_LENGTHS = (16, 26, 32)  # Base32 characters of a seed of 80, 128 and 160 bits
SAMPLE_CODES = frozenset({"123456789", "987654321", "1234567890", "0123456789"})  # runs of digits that documentation shows: never a code
SECRET_CLASSES = frozenset({"PASSWORD", "API_KEY_TOKEN", "PRIVATE_KEY"})  # their signs are content: '#' in one password, '!' in the next
# The youngest age, in completed years, of a person who holds a value. From memory of the terms of the large platforms, not checked against a source.
ONLINE_AGE = 13  # an account on a social, game, payment or developer platform
SCHOOL_AGE = 6  # a login and a password of one's own
ONLINE_CLASSES = frozenset({"API_KEY_TOKEN", "PRIVATE_KEY", "PROFILE_URL"})
SCHOOL_TYPES = ("login_name", "windows_or_directory_login", "home_directory_login")
PLATFORM_TYPES = ("social_handle", "messaging_account_id", "gaming_handle", "payment_handle")
# The e-mail addresses of an organisation that a sheet can hold (makers/contact.py): its role mailbox and the work address of the person.
MAILBOX_TYPES = ("email_role_mailbox", "email_address_work")
PUBLIC_SUFFIXES = tuple(sorted({suffix for suffixes in ORGANISATION_TLDS.values() for suffix in suffixes}, key=len, reverse=True))  # 'co.uk' before 'uk'
# Domains whose documents name the professional profiles of a person, not the private ones (a CV, a staff file, a list of authors).
WORK_DOMAINS = frozenset({"recruitment", "hr", "research"})
PRIVATE_LIFE_DOMAINS = frozenset(taxonomy.DOMAIN) - WORK_DOMAINS
# Domains whose documents quote technical text of any origin: a prompt, an incident report, an audit.
QUOTING_DOMAINS = frozenset({"assistant", "llm_ops", "security", "compliance"})
# Domains whose documents hold the lines of a shell, a server or a mail system: commands, prompts, headers, indicator lists.
SYSTEM_DOMAINS = frozenset({"software", "devops", "it_helpdesk"}) | QUOTING_DOMAINS
SERVICE_DOMAINS = SYSTEM_DOMAINS | {"adtech", "marketing", "payments", "gambling", "gaming", "telecom"}  # a service that runs on rented cloud machines
NETWORK_DOMAINS = SYSTEM_DOMAINS | {"telecom"}  # the output of network tools and of network gear
ACCOUNT_DOMAINS = SYSTEM_DOMAINS | {"support", "retail", "banking", "payments", "social", "gaming", "gambling", "telecom", "utilities", "education", "hr",
                                    "workplace", "health", "insurance", "travel", "marketing", "crypto", "investment", "family", "recruitment"}
# (entity type, start of the description of a format) -> the domains whose documents hold the format. A format that is not here names no
# product, tool or kind of file: it stands in every document that lists its entity type. The domains are a judgement of this project, not
# taken from a source; each rule removes a clear break only (a shell prompt in a forum thread, the host name of a cloud machine in a police log).
FORMAT_DOMAINS: dict[tuple[str, str], frozenset[str]] = {
    ("social_profile_url", "Instagram"): PRIVATE_LIFE_DOMAINS, ("social_profile_url", "Facebook"): PRIVATE_LIFE_DOMAINS,
    ("personal_page_url", "payment page"): PRIVATE_LIFE_DOMAINS, ("personal_page_url", "link hub"): PRIVATE_LIFE_DOMAINS,
    # the lines of a shell: a customer table dump, a forum thread or a betting log holds the login alone
    ("login_name", "in a shell prompt"): SYSTEM_DOMAINS, ("login_name", "ssh target"): SYSTEM_DOMAINS,
    # the login of the British tax portal: tax, pay and company matters, and the notes of a household
    ("login_name", "GB Government Gateway"): frozenset({"tax", "payroll", "public_admin", "company_registry", "family", "hr", "assistant"}),
    ("windows_or_directory_login", "LDAP uid"): SYSTEM_DOMAINS,  # an entry of a directory, as its tools print it
    ("home_directory_login", "share"): SYSTEM_DOMAINS | {"workplace", "hr", "education"},  # the file server of an organisation
    # an address with its port, in a mail header or in a list of indicators stands in the files of a system, not on a customer record
    ("ipv4_public", "with port"): SERVICE_DOMAINS | {"smart_home"},
    ("ipv4_public", "in a mail header"): SYSTEM_DOMAINS, ("ipv4_public", "in an indicator list"): SYSTEM_DOMAINS,
    ("ipv6_address", "link-local"): NETWORK_DOMAINS | {"smart_home", "gaming"},  # the address of one network segment: no web log shows it
    ("mac_address", "Cisco form"): NETWORK_DOMAINS,  # the way of writing of network gear
    ("os_device_id", "machine-id"): SYSTEM_DOMAINS | {"smart_home", "gaming"},  # a Linux machine: no browser or app event holds it
    # a delivery, a visit or a pick-up names the code of a door or a gate; a lock combination belongs to a locker, a bicycle or a case
    ("physical_access_code", "lock combination"): frozenset({"education", "family", "travel", "smart_home", "real_estate", "community", "hr", "workplace",
                                                           "social", "assistant", "llm_ops"}),
    ("meeting_passcode", "booking PIN"): frozenset({"travel", "support", "family", "assistant"}),
    **{("meeting_passcode", start): frozenset(taxonomy.DOMAIN) - {"travel"} for start in ("passcode", "pwd parameter", "dial-in PIN")},
    ("secret_url_token", "reset link"): ACCOUNT_DOMAINS,
    ("secret_url_token", "invite link"): SYSTEM_DOMAINS | {"workplace", "social", "gaming", "hr", "education", "community", "family", "recruitment", "support"},
    ("secret_url_token", "signed URL"): SYSTEM_DOMAINS, ("secret_url_token", "Azure SAS"): SYSTEM_DOMAINS,  # the link to a file of a cloud store
    # a machine of a cloud provider: a service that runs there, not the own machines of a police force or of a network operator
    ("hostname_internal_server", "cloud"): SERVICE_DOMAINS, ("hostname_internal_server", "with an embedded public address"): SERVICE_DOMAINS,
}
# (entity type, start of the description of a format) -> the layouts of a sheet that do not hold the format. The session cookie of a browser
# stands in an HTTP exchange (a log, a dump, a request): a deployment file holds the token of a service (reading of round 3: JSESSIONID in a
# Kubernetes manifest).
# A link with a search query or a page number is a page that somebody opened: it stands in running text, in a log and in a file of web
# traffic, never in a field or under a key that holds the website of an organisation (sheet reading of round 4: "Sitio web =
# https://.../buscar?q=ancla" in the metadata of a photo, ".../suche?q=jacke&page=4" as the website of a software release; on the plan 33
# of 355 public links held a shop search).
BROWSING_DOMAINS = frozenset({"adtech", "marketing", "devops", "security"})
# A build config of an Ethereum tool chain (Hardhat, Foundry) holds an Ethereum key, never a Bitcoin key in the wallet import format.
ETHEREUM_FILES = frozenset({"crypto_web3_config"})
FORMAT_NOT_ON_LAYOUTS: dict[tuple[str, str], frozenset[str]] = {
    ("bearer_or_session_token", "session cookie"): frozenset({"config"}), ("bearer_or_session_token", "PHP session"): frozenset({"config"}),
}
# The products of a format that only some countries have. (entity type, start of the description) -> the countries. Revolut: its sign-up
# page lists Australia, Brazil, the European Economic Area, Japan, New Zealand, Singapore, Switzerland, the United Kingdom and the United
# States (help.revolut.com, read on 2026-11-25). Cash App: its help page names the United States and the United Kingdom; from memory the
# British service closed in 2024 and a British tag starts with a pound sign, so the cash tag with '$' is made for the United States only.
# Venmo: the United States only, from memory (no page of the service was found).
FORMAT_COUNTRIES: dict[tuple[str, str], frozenset[str]] = {
    ("payment_handle", "cash tag"): frozenset({"US"}), ("payment_handle", "Venmo"): frozenset({"US"}),
    ("payment_handle", "Revolut"): frozenset({"US", "GB", "IE", "AU", "FR", "BE", "CH_FR", "CH_DE", "ES", "DE", "AT", "IT", "PT", "BR"}),
}
# Field labels that are the words of a system: (the words, the domains whose documents show such a label). A receipt, a customer record or a
# device list of a home names the address with a word of the language ("IP address"), not with the name of an HTTP header or of a tool output.
LABEL_DOMAINS = (
    (re.compile(r"x-forwarded|x-real-ip|x-originating", re.IGNORECASE), SYSTEM_DOMAINS | {"adtech"}),
    (re.compile(r"hwaddr|\bether\b|\binet6?\b", re.IGNORECASE), NETWORK_DOMAINS),
)
PERCENT_CODE = re.compile(r"%[0-9A-Fa-f]{2}")  # a percent-encoded character of a URL

COUNTRY_TLDS = {
    "US": ("com", "net", "org", "us"), "GB": ("co.uk", "uk", "com"), "IE": ("ie", "com"), "AU": ("com.au", "net.au", "com"),
    "CA": ("ca", "com"), "FR": ("fr", "com"), "BE": ("be", "com"), "CH_FR": ("ch", "com"), "QC": ("ca", "qc.ca", "com"),
    "ES": ("es", "com"), "MX": ("com.mx", "mx", "com"), "AR": ("com.ar", "ar", "com"), "CO": ("com.co", "co"),
    "DE": ("de", "com"), "AT": ("at", "com"), "CH_DE": ("ch", "com"), "IT": ("it", "com"), "PT": ("pt", "com"), "BR": ("com.br", "com"),
}

# ---------- words ----------

# Words that people put in a password, as they type them (no accents).
PASSWORD_WORDS = {
    "en": ("Summer", "Winter", "Sunshine", "Dragon", "Monkey", "Liverpool", "Welcome", "Football", "Princess", "London", "Shadow", "Tigger",
           "Charlie", "Cookie", "Baseball", "Chelsea", "Autumn", "Arsenal"),
    "fr": ("Soleil", "Marseille", "Bonjour", "Doudou", "Loulou", "Vacances", "Printemps", "Chocolat", "Paris", "Nounours", "Jetaime",
           "Chouchou", "Tigrou", "Bretagne", "Coucou", "Motdepasse", "Lyon", "Azerty"),
    "es": ("Verano", "Madrid", "Sevilla", "Tequiero", "Estrella", "Mariposa", "Futbol", "Princesa", "Chocolate", "Bonita", "Barcelona",
           "Corazon", "Familia", "Primavera", "Hola", "Carino"),
    "de": ("Sommer", "Winter", "Hamburg", "Schatz", "Passwort", "Fussball", "Sonnenschein", "Berlin", "Hallo", "Kuchen", "Schalke",
           "Dortmund", "Sternchen", "Urlaub", "Herbst", "Mausi"),
    "it": ("Estate", "Juventus", "Napoli", "Amore", "Ciao", "Stella", "Milano", "Cucciolo", "Pizza", "Forza", "Roma", "Inter", "Tesoro",
           "Primavera", "Sole", "Farfalla"),
    "pt": ("Verao", "Benfica", "Lisboa", "Flamengo", "Amor", "Estrela", "Saudade", "Porto", "Brasil", "Familia", "Sporting", "Felicidade",
           "Primavera", "Coracao", "Palmeiras", "Gatinho"),
}
# Common words for passphrases, written as in a dictionary (German nouns with their capital).
PASSPHRASE_WORDS = {
    "en": ("lamp cloud drawer bike river stone garden window pencil bridge candle forest orange purple silver market rabbit turtle engine "
           "planet ladder mirror pocket button coffee butter cheese winter summer monday yellow gentle quiet happy brave seven dance paint "
           "climb whistle anchor basket blanket chimney curtain feather hammer island jacket kettle lantern meadow napkin oyster pillow "
           "quarter saddle tunnel violin walnut").split(),
    "fr": ("lampe nuage tiroir vélo rivière pierre jardin fenêtre crayon pont bougie forêt orange violet argent marché lapin tortue moteur "
           "planète échelle miroir poche bouton café beurre fromage hiver été lundi jaune calme joyeux brave sept danse peinture chemin "
           "sifflet ancre panier couverture cheminée rideau plume marteau île veste bouilloire lanterne prairie serviette huître oreiller "
           "quartier selle tunnel violon noix chapeau").split(),
    "es": ("lámpara nube cajón bici río piedra jardín ventana lápiz puente vela bosque naranja morado plata mercado conejo tortuga motor "
           "planeta escalera espejo bolsillo botón café mantequilla queso invierno verano lunes amarillo tranquilo feliz valiente siete "
           "baile pintura camino silbato ancla cesta manta chimenea cortina pluma martillo isla chaqueta tetera farol pradera servilleta "
           "ostra almohada barrio montura túnel violín nuez sombrero").split(),
    "de": ("Lampe Wolke Schublade Fahrrad Fluss Stein Garten Fenster Bleistift Brücke Kerze Wald orange lila Silber Markt Hase Schildkröte "
           "Motor Planet Leiter Spiegel Tasche Knopf Kaffee Butter Käse Winter Sommer Montag gelb ruhig fröhlich mutig sieben Tanz Farbe "
           "Weg Pfeife Anker Korb Decke Kamin Vorhang Feder Hammer Insel Jacke Kessel Laterne Wiese Serviette Auster Kissen Viertel Sattel "
           "Tunnel Geige Walnuss Hut").split(),
    "it": ("lampada nuvola cassetto bici fiume pietra giardino finestra matita ponte candela bosco arancia viola argento mercato coniglio "
           "tartaruga motore pianeta scala specchio tasca bottone caffè burro formaggio inverno estate lunedì giallo tranquillo felice "
           "coraggioso sette danza pittura sentiero fischietto ancora cesto coperta camino tenda piuma martello isola giacca bollitore "
           "lanterna prato tovagliolo ostrica cuscino quartiere sella galleria violino noce cappello").split(),
    "pt": ("lâmpada nuvem gaveta bicicleta rio pedra jardim janela lápis ponte vela floresta laranja roxo prata mercado coelho tartaruga "
           "motor planeta escada espelho bolso botão café manteiga queijo inverno verão segunda amarelo calmo feliz corajoso sete dança "
           "pintura caminho apito âncora cesto manta chaminé cortina pena martelo ilha casaco chaleira lanterna prado guardanapo ostra "
           "almofada bairro sela túnel violino noz chapéu").split(),
}
# The first word of a temporary password in the three languages that the taxonomy gives a format for.
WELCOME_WORDS = {
    "en": ("Welcome", "Welcome", "Password", "ChangeMe", "Start", "Hello", "NewUser"),
    "fr": ("Bienvenue", "Bienvenue", "Bonjour", "Motdepasse", "Provisoire", "Changer"),
    "de": ("Start", "Start", "Willkommen", "Passwort", "Neustart", "Hallo"),
}
TEMPORARY_WORDS = {
    "en": ("Temp", "Tmp", "Reset", "Init", "Start"), "fr": ("Temp", "Tmp", "Provisoire", "Init", "Reinit"),
    "es": ("Temp", "Tmp", "Temporal", "Clave", "Inicio"), "de": ("Temp", "Tmp", "Start", "Init", "Neu"),
    "it": ("Temp", "Tmp", "Provvisoria", "Init", "Avvio"), "pt": ("Temp", "Tmp", "Provisoria", "Senha", "Inicio"),
}
HOME_WORDS = {
    "en": ("home", "house", "wifi", "family"), "fr": ("maison", "wifi", "famille", "chez"), "es": ("casa", "wifi", "familia", "hogar"),
    "de": ("haus", "wlan", "familie", "zuhause"), "it": ("casa", "wifi", "famiglia", "rete"), "pt": ("casa", "wifi", "familia", "rede"),
}
KEYBOARD_WALKS = {
    "qwerty": ("qwerty", "qwertyuiop", "asdfgh", "asdfghjkl", "zxcvbnm", "1qaz2wsx", "qazwsx", "1q2w3e4r", "qweasd"),
    "azerty": ("azerty", "azertyuiop", "qsdfgh", "qsdfghjklm", "wxcvbn", "aqwzsx", "1a2z3e4r", "azeqsd"),
    "qwertz": ("qwertz", "qwertzuiop", "asdfgh", "asdfghjkl", "yxcvbnm", "1qay2wsx", "qaywsx", "1q2w3e4r", "qweasd"),
}
KEYBOARDS = {"FR": "azerty", "BE": "azerty", "DE": "qwertz", "AT": "qwertz", "CH_DE": "qwertz", "CH_FR": "qwertz"}  # the others: qwerty
HANDLE_ADJECTIVES = ("shadow", "pixel", "turbo", "lucky", "cosmic", "retro", "night", "silent", "crazy", "happy", "dark", "blue", "little", "super")
HANDLE_NOUNS = ("ninja", "storm", "rocket", "pizza", "panda", "wolf", "ghost", "drift", "nova", "fox", "tiger", "owl", "rider", "gamer")
GAME_NAMES = ("Nyx", "Solaris", "Kael", "Zephyr", "Vex", "Orion", "Lyra", "Draven", "Astra", "Riven", "Thorne", "Ember", "Onyx", "Sable", "Kira", "Raze",
              "Mira", "Talon", "Vega", "Corvus")
FEDIVERSE_HOSTS = ("mastodon.example", "social.example", "mastodon.social", "mastodon.online", "fosstodon.org", "mstdn.social")
MATRIX_SERVERS = ("matrix.org", "matrix.example", "chat.example", "synapse.example")
PLATFORM_CUES = ("IG", "Insta", "Instagram", "TikTok", "Snap", "Telegram")
NETBIOS_DOMAINS = ("CORP", "AD", "INTRA", "OFFICE", "HQ", "EMEA", "INTERNAL", "GROUP")
DIRECTORY_LABELS = ("corp", "ad", "intra", "office", "hq")
DIRECTORY_UNITS = ("People", "Users", "Staff", "Employees")
PAGE_WORDS = {
    "en": ("contact", "about", "about-us", "services", "products", "opening-hours", "news", "careers", "support", "faq"),
    "fr": ("contact", "a-propos", "services", "produits", "horaires", "actualites", "aide", "mentions-legales"),
    "es": ("contacto", "sobre-nosotros", "servicios", "productos", "horario", "noticias", "ayuda", "aviso-legal"),
    "de": ("kontakt", "ueber-uns", "leistungen", "produkte", "oeffnungszeiten", "aktuelles", "hilfe", "impressum"),
    "it": ("contatti", "chi-siamo", "servizi", "prodotti", "orari", "notizie", "assistenza", "dove-siamo"),
    "pt": ("contacto", "sobre-nos", "servicos", "produtos", "horario", "noticias", "ajuda", "quem-somos"),
}
SEARCH_WORDS = {"en": "search", "fr": "recherche", "es": "buscar", "de": "suche", "it": "cerca", "pt": "pesquisa"}
STAFF_WORDS = {
    "en": ("staff", "people", "team"), "fr": ("equipe", "personnel", "annuaire"), "es": ("equipo", "personal", "profesorado"),
    "de": ("team", "mitarbeiter", "personen"), "it": ("staff", "persone", "docenti"), "pt": ("equipa", "pessoas", "docentes"),
}
USER_PATHS = ("users", "u", "profile", "members", "people", "accounts")
USER_PAGES = ("orders", "settings", "invoices", "bookings", "messages")
# The path of a record of a person: (collection, page, the domains whose systems hold the collection; empty: every domain).
RECORD_PATHS = (
    ("patients", "chart", frozenset({"health", "pharmacy", "insurance"})), ("customers", "invoices", frozenset()), ("students", "grades", frozenset({"education"})),
    ("employees", "payslips", frozenset({"hr", "payroll", "workplace"})), ("members", "bookings", frozenset()), ("clients", "documents", frozenset()),
)
USER_PARAMETERS = ("user", "username", "uid", "login", "member")
ACCOUNT_PAGES = ("account", "profile", "orders", "dashboard", "settings")
PORTS = (22, 25, 80, 443, 587, 993, 3000, 3306, 5432, 6379, 8000, 8080, 8443, 9090, 51820)
PRIVATE_NETWORKS = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
IPV6_PREFIXES = ("2a01", "2a02", "2a00", "2001", "2600", "2607", "2620", "2800", "2804", "2400", "2403")
INTERFACES = ("eth0", "eth1", "en0", "wlan0", "ens3", "enp3s0", "wlp2s0")
IMEI_BODIES = ("35", "86", "01", "99", "45", "49")  # the first two digits of an IMEI name the body that gave the type code
# The mobile networks of a country, by the country code that starts the description of its IMSI and ICCID format:
# (mobile country code of ITU E.212, country calling code, mobile network codes). The network codes are from memory.
NETWORKS = {
    "FR": ("208", "33", ("01", "10", "15", "20")), "US": ("310", "1", ("260", "410", "150", "120")), "GB": ("234", "44", ("10", "15", "20", "30")),
    "IE": ("272", "353", ("01", "02", "03", "05")), "AU": ("505", "61", ("01", "02", "03")), "CA": ("302", "1", ("220", "610", "720", "370")),
    "BE": ("206", "32", ("01", "10", "20")), "CH": ("228", "41", ("01", "02", "03")), "ES": ("214", "34", ("01", "03", "04", "07")),
    "MX": ("334", "52", ("020", "030", "050", "090")), "AR": ("722", "54", ("310", "070", "340", "341")), "CO": ("732", "57", ("101", "123", "103", "111")),
    "DE": ("262", "49", ("01", "02", "03", "07")), "AT": ("232", "43", ("01", "03", "05", "10")), "IT": ("222", "39", ("01", "10", "88", "99")),
    "PT": ("268", "351", ("01", "03", "06")), "BR": ("724", "55", ("05", "06", "10", "11", "02", "03", "04")),
}
ICCID_LENGTHS = {"DE": 20}  # the other countries: 19 digits
# The digits of an EID after '89': the country code and the issuer number of a chip maker (from memory).
EID_ISSUERS = ("049032", "033023", "033024", "044045", "001012", "034011", "043051")
RIO_OPERATORS = ("01", "02", "03", "04")  # Orange, SFR, Bouygues, Free
SMDP_HOSTS = ("smdp.example-carrier.net", "rsp.mobile.example", "smdpplus.telecom.example", "esim.carrier.example", "sm-dp.example-mobile.net")
SERVICE_LOGINS = ("app", "postgres", "admin", "root", "svc_app", "deploy", "backup", "api", "webapp", "report", "etl")  # service accounts: no label
DATABASES = ("orders", "crm", "app", "shop", "billing", "inventory", "hr", "portal", "analytics")
HOME_PATHS = {
    "Linux": ("/home/{value}", "/home/{value}/projects/app", "/home/{value}/Documents", "/home/{value}/.bashrc", "/home/{value}/public_html"),
    "macOS": ("/Users/{value}", "/Users/{value}/Library/Logs", "/Users/{value}/Documents", "/Users/{value}/Desktop"),
    "Windows": ("C:\\Users\\{value}", "C:\\Users\\{value}\\AppData\\Local\\Temp", "C:\\Users\\{value}\\Documents", "C:\\Users\\{value}\\Desktop"),
    "share": ("\\\\{host}\\homes\\{value}", "\\\\{host}\\users\\{value}", "\\\\{host}\\profiles$\\{value}"),
}
API_PATHS = ("v1/orders", "v1/customers", "v2/users", "v1/invoices", "api/export", "v1/reports")
REPOSITORIES = ("team/app", "infra/deploy", "web/shop", "data/etl", "tools/scripts", "backend/api")
STORED_FILES = ("exports/report.pdf", "uploads/scan-0042.pdf", "backups/db.sql.gz", "documents/contract.pdf", "invoices/statement.pdf")
ASSET_DEPARTMENTS = ("IT", "HW", "INV", "EQ")
ASSET_KINDS = ("LT", "PC", "NB", "MB", "TAB", "MON")
LAPTOP_MODELS = ("MacBook-Pro", "MacBook-Air", "iMac", "Mac-mini", "Mac-Studio", "ThinkPad", "Laptop", "PC")
PHONE_MODELS = ("iPhone", "iPad", "Galaxy-S23", "Galaxy-S24", "Galaxy-A54", "Pixel-8", "Pixel-9", "Redmi-Note-13", "OnePlus-12")
OWNER_WORDS = {"fr": "de", "es": "de", "de": "von", "it": "di", "pt": "de"}  # 'MacBook-Pro-de-Marie'; English writes 'Maries-MacBook-Pro'
MACHINE_PREFIXES = ("LAPTOP", "PC", "NB", "WS", "DESKTOP", "MAC")
SERVER_ROLES = ("db", "web", "app", "api", "mail", "fs", "dc", "git", "ci", "vpn", "proxy", "backup", "erp", "crm", "print", "log", "cache", "mq",
                "auth", "build")
# domain -> the roles of the machines that the systems of the domain run beside the usual ones: half of the machine names of a document of
# the domain hold such a role (a match server in a game log, the dispatch system in a police log).
DOMAIN_SERVER_ROLES = {
    "gaming": ("game", "lobby", "match", "login", "chat", "shard"), "gambling": ("bet", "odds", "wallet", "game"),
    "police": ("cad", "anpr", "dispatch", "rms"), "automotive": ("telematics", "ota", "diag", "fleet"), "smart_home": ("hub", "mqtt", "nas", "cam"),
    "utilities": ("scada", "meter", "hist", "telemetry"), "telecom": ("radius", "aaa", "sip", "dhcp"), "payments": ("pay", "gateway", "ledger", "hsm"),
    "adtech": ("track", "bid", "pixel", "collect"), "marketing": ("crm", "consent", "campaign", "mailer"),
}
SERVER_STAGES = ("prod", "stg", "dev", "test", "int", "qa")
MACHINE_PATTERNS = ("{role}-{stage}-{number:02d}", "srv-{role}{number:02d}", "{role}-{number:02d}", "{stage}-{role}{number}", "{role}-{stage}{number}")
INTERNAL_LABELS = ("internal", "int", "corp", "intra", "prod", "lan", "infra")
LOCAL_SUFFIXES = ("local", "lan", "internal", "intranet")
CLOUD_REGIONS = ("eu-west-1", "eu-west-2", "eu-west-3", "eu-central-1", "eu-south-1", "eu-south-2", "eu-north-1", "us-east-2", "us-west-2",
                 "ca-central-1", "sa-east-1", "ap-southeast-2")
CISCO_TYPE7_KEY = "dsfd;kfoA,.iyewrkldJKDHSUBsgvca69834ncxv9873254k;fg87"  # the public constant of the Cisco type 7 encoding

BIP39_WORDS = """
abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action
actor actress actual adapt add addict address adjust admit adult advance advice aerobic affair afford afraid again age agent agree ahead aim air
airport aisle alarm album alcohol alert alien all alley allow almost alone alpha already also alter always amateur amazing among amount amused analyst
anchor ancient anger angle angry animal ankle announce annual another answer antenna antique anxiety any apart apology appear apple approve april arch
arctic area arena argue arm armed armor army around arrange arrest arrive arrow art artefact artist artwork ask aspect assault asset assist assume
asthma athlete atom attack attend attitude attract auction audit august aunt author auto autumn average avocado avoid awake aware away awesome awful
awkward axis baby bachelor bacon badge bag balance balcony ball bamboo banana banner bar barely bargain barrel base basic basket battle beach bean
beauty because become beef before begin behave behind believe below belt bench benefit best betray better between beyond bicycle bid bike bind biology
bird birth bitter black blade blame blanket blast bleak bless blind blood blossom blouse blue blur blush board boat body boil bomb bone bonus book
boost border boring borrow boss bottom bounce box boy bracket brain brand brass brave bread breeze brick bridge brief bright bring brisk broccoli
broken bronze broom brother brown brush bubble buddy budget buffalo build bulb bulk bullet bundle bunker burden burger burst bus business busy butter
buyer buzz cabbage cabin cable cactus cage cake call calm camera camp can canal cancel candy cannon canoe canvas canyon capable capital captain car
carbon card cargo carpet carry cart case cash casino castle casual cat catalog catch category cattle caught cause caution cave ceiling celery cement
census century cereal certain chair chalk champion change chaos chapter charge chase chat cheap check cheese chef cherry chest chicken chief child
chimney choice choose chronic chuckle chunk churn cigar cinnamon circle citizen city civil claim clap clarify claw clay clean clerk clever click
client cliff climb clinic clip clock clog close cloth cloud clown club clump cluster clutch coach coast coconut code coffee coil coin collect color
column combine come comfort comic common company concert conduct confirm congress connect consider control convince cook cool copper copy coral core
corn correct cost cotton couch country couple course cousin cover coyote crack cradle craft cram crane crash crater crawl crazy cream credit creek
crew cricket crime crisp critic crop cross crouch crowd crucial cruel cruise crumble crunch crush cry crystal cube culture cup cupboard curious
current curtain curve cushion custom cute cycle dad damage damp dance danger daring dash daughter dawn day deal debate debris decade december decide
decline decorate decrease deer defense define defy degree delay deliver demand demise denial dentist deny depart depend deposit depth deputy derive
describe desert design desk despair destroy detail detect develop device devote diagram dial diamond diary dice diesel diet differ digital dignity
dilemma dinner dinosaur direct dirt disagree discover disease dish dismiss disorder display distance divert divide divorce dizzy doctor document dog
doll dolphin domain donate donkey donor door dose double dove draft dragon drama drastic draw dream dress drift drill drink drip drive drop drum dry
duck dumb dune during dust dutch duty dwarf dynamic eager eagle early earn earth easily east easy echo ecology economy edge edit educate effort egg
eight either elbow elder electric elegant element elephant elevator elite else embark embody embrace emerge emotion employ empower empty enable enact
end endless endorse enemy energy enforce engage engine enhance enjoy enlist enough enrich enroll ensure enter entire entry envelope episode equal
equip era erase erode erosion error erupt escape essay essence estate eternal ethics evidence evil evoke evolve exact example excess exchange excite
exclude excuse execute exercise exhaust exhibit exile exist exit exotic expand expect expire explain expose express extend extra eye eyebrow fabric
face faculty fade faint faith fall false fame family famous fan fancy fantasy farm fashion fat fatal father fatigue fault favorite feature february
federal fee feed feel female fence festival fetch fever few fiber fiction field figure file film filter final find fine finger finish fire firm first
fiscal fish fit fitness fix flag flame flash flat flavor flee flight flip float flock floor flower fluid flush fly foam focus fog foil fold follow
food foot force forest forget fork fortune forum forward fossil foster found fox fragile frame frequent fresh friend fringe frog front frost frown
frozen fruit fuel fun funny furnace fury future gadget gain galaxy gallery game gap garage garbage garden garlic garment gas gasp gate gather gauge
gaze general genius genre gentle genuine gesture ghost giant gift giggle ginger giraffe girl give glad glance glare glass glide glimpse globe gloom
glory glove glow glue goat goddess gold good goose gorilla gospel gossip govern gown grab grace grain grant grape grass gravity great green grid grief
grit grocery group grow grunt guard guess guide guilt guitar gun gym habit hair half hammer hamster hand happy harbor hard harsh harvest hat have hawk
hazard head health heart heavy hedgehog height hello helmet help hen hero hidden high hill hint hip hire history hobby hockey hold hole holiday hollow
home honey hood hope horn horror horse hospital host hotel hour hover hub huge human humble humor hundred hungry hunt hurdle hurry hurt husband hybrid
ice icon idea identify idle ignore ill illegal illness image imitate immense immune impact impose improve impulse inch include income increase index
indicate indoor industry infant inflict inform inhale inherit initial inject injury inmate inner innocent input inquiry insane insect inside inspire
install intact interest into invest invite involve iron island isolate issue item ivory jacket jaguar jar jazz jealous jeans jelly jewel job join joke
journey joy judge juice jump jungle junior junk just kangaroo keen keep ketchup key kick kid kidney kind kingdom kiss kit kitchen kite kitten kiwi
knee knife knock know lab label labor ladder lady lake lamp language laptop large later latin laugh laundry lava law lawn lawsuit layer lazy leader
leaf learn leave lecture left leg legal legend leisure lemon lend length lens leopard lesson letter level liar liberty library license life lift light
like limb limit link lion liquid list little live lizard load loan lobster local lock logic lonely long loop lottery loud lounge love loyal lucky
luggage lumber lunar lunch luxury lyrics machine mad magic magnet maid mail main major make mammal man manage mandate mango mansion manual maple
marble march margin marine market marriage mask mass master match material math matrix matter maximum maze meadow mean measure meat mechanic medal
media melody melt member memory mention menu mercy merge merit merry mesh message metal method middle midnight milk million mimic mind minimum minor
minute miracle mirror misery miss mistake mix mixed mixture mobile model modify mom moment monitor monkey monster month moon moral more morning
mosquito mother motion motor mountain mouse move movie much muffin mule multiply muscle museum mushroom music must mutual myself mystery myth naive
name napkin narrow nasty nation nature near neck need negative neglect neither nephew nerve nest net network neutral never news next nice night noble
noise nominee noodle normal north nose notable note nothing notice novel now nuclear number nurse nut oak obey object oblige obscure observe obtain
obvious occur ocean october odor off offer office often oil okay old olive olympic omit once one onion online only open opera opinion oppose option
orange orbit orchard order ordinary organ orient original orphan ostrich other outdoor outer output outside oval oven over own owner oxygen oyster
ozone pact paddle page pair palace palm panda panel panic panther paper parade parent park parrot party pass patch path patient patrol pattern pause
pave payment peace peanut pear peasant pelican pen penalty pencil people pepper perfect permit person pet phone photo phrase physical piano picnic
picture piece pig pigeon pill pilot pink pioneer pipe pistol pitch pizza place planet plastic plate play please pledge pluck plug plunge poem poet
point polar pole police pond pony pool popular portion position possible post potato pottery poverty powder power practice praise predict prefer
prepare present pretty prevent price pride primary print priority prison private prize problem process produce profit program project promote proof
property prosper protect proud provide public pudding pull pulp pulse pumpkin punch pupil puppy purchase purity purpose purse push put puzzle pyramid
quality quantum quarter question quick quit quiz quote rabbit raccoon race rack radar radio rail rain raise rally ramp ranch random range rapid rare
rate rather raven raw razor ready real reason rebel rebuild recall receive recipe record recycle reduce reflect reform refuse region regret regular
reject relax release relief rely remain remember remind remove render renew rent reopen repair repeat replace report require rescue resemble resist
resource response result retire retreat return reunion reveal review reward rhythm rib ribbon rice rich ride ridge rifle right rigid ring riot ripple
risk ritual rival river road roast robot robust rocket romance roof rookie room rose rotate rough round route royal rubber rude rug rule run runway
rural sad saddle sadness safe sail salad salmon salon salt salute same sample sand satisfy satoshi sauce sausage save say scale scan scare scatter
scene scheme school science scissors scorpion scout scrap screen script scrub sea search season seat second secret section security seed seek segment
select sell seminar senior sense sentence series service session settle setup seven shadow shaft shallow share shed shell sheriff shield shift shine
ship shiver shock shoe shoot shop short shoulder shove shrimp shrug shuffle shy sibling sick side siege sight sign silent silk silly silver similar
simple since sing siren sister situate six size skate sketch ski skill skin skirt skull slab slam sleep slender slice slide slight slim slogan slot
slow slush small smart smile smoke smooth snack snake snap sniff snow soap soccer social sock soda soft solar soldier solid solution solve someone
song soon sorry sort soul sound soup source south space spare spatial spawn speak special speed spell spend sphere spice spider spike spin spirit
split spoil sponsor spoon sport spot spray spread spring spy square squeeze squirrel stable stadium staff stage stairs stamp stand start state stay
steak steel stem step stereo stick still sting stock stomach stone stool story stove strategy street strike strong struggle student stuff stumble
style subject submit subway success such sudden suffer sugar suggest suit summer sun sunny sunset super supply supreme sure surface surge surprise
surround survey suspect sustain swallow swamp swap swarm swear sweet swift swim swing switch sword symbol symptom syrup system table tackle tag tail
talent talk tank tape target task taste tattoo taxi teach team tell ten tenant tennis tent term test text thank that theme then theory there they
thing this thought three thrive throw thumb thunder ticket tide tiger tilt timber time tiny tip tired tissue title toast tobacco today toddler toe
together toilet token tomato tomorrow tone tongue tonight tool tooth top topic topple torch tornado tortoise toss total tourist toward tower town toy
track trade traffic tragic train transfer trap trash travel tray treat tree trend trial tribe trick trigger trim trip trophy trouble truck true truly
trumpet trust truth try tube tuition tumble tuna tunnel turkey turn turtle twelve twenty twice twin twist two type typical ugly umbrella unable
unaware uncle uncover under undo unfair unfold unhappy uniform unique unit universe unknown unlock until unusual unveil update upgrade uphold upon
upper upset urban urge usage use used useful useless usual utility vacant vacuum vague valid valley valve van vanish vapor various vast vault vehicle
velvet vendor venture venue verb verify version very vessel veteran viable vibrant vicious victory video view village vintage violin virtual virus
visa visit visual vital vivid vocal voice void volcano volume vote voyage wage wagon wait walk wall walnut want warfare warm warrior wash wasp waste
water wave way wealth weapon wear weasel weather web wedding weekend weird welcome west wet whale what wheat wheel when where whip whisper wide width
wife wild will win window wine wing wink winner winter wire wisdom wise wish witness wolf woman wonder wood wool word work world worry worth wrap
wreck wrestle wrist write wrong yard year yellow you young youth zebra zero zone zoo
""".split()

# ---------- what a format gives ----------


@dataclass(frozen=True)
class Shown:
    """A value as one format writes it.

    syntax: what stands around the value outside a field or a cell: a template with '{value}' and the names of `others`. Empty: the value stands alone.
    cue: the cue that the syntax holds (a key, a header name, a command).
    others: name in the syntax -> (string, entity type id) of another labelled piece of the syntax (a host, a login, a URL).
    whole: also in a field or a cell the content is the whole syntax (a path), not the value alone.
    split: the pieces of a value with several classes, in order: (string, entity type id). Empty: the value is one piece, or one piece per line.
    labels: field labels that the maker holds for this format, in the language of the document.
    format: the description of the taxonomy format, where the value decides it and not the draw.
    insert: code must put the syntax into the document, because the matching of a copied text does not find the value in it.
    """

    value: str
    syntax: str = ""
    cue: str = ""
    others: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    whole: bool = False
    split: tuple[tuple[str, str], ...] = ()
    labels: tuple[str, ...] = ()
    format: str = ""
    insert: bool = False


Builder = Callable[[random.Random, Context], "str | Shown"]


def _within(build: Callable[[random.Random, Context], str], *forms: tuple[str, str]) -> Builder:
    """A builder of a value inside one of the syntax forms. A form is (cue, template with '{value}')."""

    def shown(rng: random.Random, context: Context) -> Shown:
        cue, syntax = rng.choice(forms)
        return Shown(build(rng, context), syntax, cue)

    return shown


def _held(key: str, build: Builder) -> Builder:
    """A builder of a value that the sheet person holds once: every call for one person gives the same value (common.owned).
    In a record set (Context.column is set) the person stands in one row and the value is made once: it is drawn for the row."""
    return lambda rng, context: build(rng if context.column else owned(context.person, key), context)


def _shared(context: Context, key: str) -> random.Random:
    """A generator that gives the same draws for every person of one document: for a convention of the organisation that keeps the
    accounts, such as the form of its logins. Its seed is the organisation of the sheet (in a record set: of the first row, whose
    values every further row gets as Context.column), the document type, the country and the date."""
    first_row = dataclasses.replace(context, values=context.column) if context.column else context
    return random.Random(f"{key} {context.country} {context.today.isoformat()} {context.document_type} {sheet_organisation(first_row)}")


def _sheet_string(context: Context, entity_type_id: str) -> str | None:
    """The string of this entity type that the person already has on the sheet, or None."""
    made = context.values.get(entity_type_id)
    if made is None:
        return None
    part = next(part for part in pieces(entity_type_id, made) if part.entity_type == entity_type_id)
    return made.text[part.start:part.end]


# ---------- small helpers ----------


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _b64url(data: bytes) -> str:
    """Base64url without padding, as in a JWT."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _shaped(*parts: str | tuple[str, tuple[int, ...]]) -> Callable[[random.Random, Context], str]:
    """A builder of a token with a fixed shape. A part is a literal string, or (alphabet, lengths to choose from). A token
    with '%' in front of two hexadecimal digits is drawn again: it would look percent-encoded."""

    def build(rng: random.Random, _context: Context) -> str:
        while True:
            text = "".join(part if isinstance(part, str) else token(rng, part[0], rng.choice(part[1])) for part in parts)
            if not PERCENT_CODE.search(text):
                return text

    return build


def _code(rng: random.Random, length: int) -> str:
    """Digits of a PIN or code. Never a four-digit year: a year in the text would look the same."""
    while True:
        code = random_digits(rng, length)
        if length != 4 or not 1900 <= int(code) <= 2099:
            return code


def _is_day(year: int, month: int, day: int) -> bool:
    """True if the three numbers are a day of the years 1900 to 2099."""
    try:
        datetime.date(year, month, day)
    except ValueError:
        return False
    return 1900 <= year <= 2099


def _reads_as_day(digits: str) -> bool:
    """True if the first or the last 8 digits of a code are a full day in digits: year-month-day, day-month-year or month-day-year."""
    for run in (digits[:8], digits[-8:]):
        first, second, third, fourth = int(run[:2]), int(run[2:4]), int(run[4:6]), int(run[6:])
        if _is_day(first * 100 + second, third, fourth) or _is_day(third * 100 + fourth, second, first) or _is_day(third * 100 + fourth, first, second):
            return True
    return False


def _long_code(length: int, separator: str = "") -> Callable[[random.Random, Context], str]:
    """A builder of an access code of 8 to 12 digits (decision D40 N3), plain or in groups of three. The code starts with no zero, holds no
    full day in digits (20240317) and is no run that documentation shows."""

    def build(rng: random.Random, _context: Context) -> str:
        while True:
            digits = token(rng, NONZERO, 1) + random_digits(rng, length - 1)
            if not _reads_as_day(digits) and digits not in SAMPLE_CODES and len(set(digits)) > 2:
                return in_groups(digits, 3, separator) if separator else digits

    return build


def _seconds_before(rng: random.Random, context: Context, days: int) -> int:
    """The Unix time of a moment up to `days` days before the date of the document."""
    moment = datetime.datetime.combine(context.today, datetime.time(rng.randrange(24), rng.randrange(60), rng.randrange(60)), datetime.UTC)
    return int((moment - datetime.timedelta(days=rng.randint(1, days))).timestamp())


# ---------- names, logins, domains ----------


def _ascii_words(text: str) -> list[str]:
    """The words of a name in ASCII letters: 'José Luis' -> ['Jose', 'Luis'], 'Strauß' -> ['Strauss']."""
    return re.findall(r"[A-Za-z]+", latin(text).encode("ascii", "ignore").decode())


def _fold(text: str) -> str:
    """A name as one lower-case ASCII word: 'de la Cruz' -> 'delacruz'."""
    return "".join(_ascii_words(text)).lower()


def _skeleton(word: str) -> str:
    """The first letter and the next consonants, three letters at most: 'dupont' -> 'dpn'."""
    return (word[0] + "".join(char for char in word[1:] if char not in "aeiouy"))[:3]


def _name_forms(context: Context) -> dict[str, str]:
    """The pieces that logins and handles are built from: the folded name of the sheet person and the birth year."""
    given, family = _fold(context.person.given), _fold(context.person.family)
    if not given or not family:
        raise ValueError(f"the name {context.person.given!r} {context.person.family!r} has no Latin letter")
    return {
        "g": given, "f": family, "i": given[0], "j": family[0], "c": given[:3], "s": _skeleton(family),
        "G": given.capitalize(), "F": family.capitalize(), "J": family[0].upper(), "y": f"{context.person.birth.year % 100:02d}",
    }


def _from_name(rng: random.Random, context: Context, styles: tuple[str, ...]) -> str:
    """A login or handle of the sheet person in one of the styles ('{i}{f}' -> 'mdupont').

    A very short name gets the birth year, so that the value is long enough for free matching. A style with '{y}'
    must hold three other characters or more.
    """
    name = rng.choice(styles).format(**_name_forms(context))
    return name if len(name) >= MIN_LENGTH else f"{name}{context.person.birth.year}"


INITIAL_LOGINS = ("{i}{f}", "{i}{f}", "{i}{f}{y}", "{f}{i}")
DOTTED_LOGINS = ("{g}.{f}", "{g}.{f}", "{f}.{g}", "{i}.{f}")


def _login(context: Context) -> str:
    """The login of the sheet person. A person has one login; the logins of one document are all dotted or all not."""
    return _from_name(owned(context.person, "login"), context, _shared(context, "login").choice((INITIAL_LOGINS, DOTTED_LOGINS)))


def _word_handle(rng: random.Random, separators: tuple[str, ...]) -> str:
    """A handle that is not a name: 'night_panda42'."""
    number = rng.choice(("", str(rng.randint(1, 99)), str(rng.randint(1, 9999))))
    return f"{rng.choice(HANDLE_ADJECTIVES)}{rng.choice(separators)}{rng.choice(HANDLE_NOUNS)}{number}"


def _tld(rng: random.Random, context: Context) -> str:
    return "example" if rng.random() < RESERVED_SHARE else rng.choice(COUNTRY_TLDS[context.country])


def _mailbox_domain(context: Context) -> str | None:
    """The domain of the organisation whose e-mail address the sheet already holds (MAILBOX_TYPES): the label in front of the public suffix of
    the address, and that suffix. None when the sheet holds no such address."""
    for entity_type_id in MAILBOX_TYPES:
        if entity_type_id in context.values:
            host = written_address(_sheet_string(context, entity_type_id), context.lang).rpartition("@")[2].lower()
            suffix = next((suffix for suffix in PUBLIC_SUFFIXES if host.endswith(f".{suffix}")), host.rpartition(".")[2])
            return f"{host[:-len(suffix) - 1].rpartition('.')[2]}.{suffix}"
    return None


def _company_domain(rng: random.Random, context: Context) -> str:
    """The domain of the organisation of the document: of the organisation that the sheet holds (common.organisation_domain: the same in every
    maker module), else of the organisation whose e-mail address the sheet holds, else of a company that stands for it (common.own_companies)."""
    name = sheet_organisation(context)
    if name is not None:
        return organisation_domain(name, context.country)
    return _mailbox_domain(context) or organisation_domain(rng.choice(own_companies(context)), context.country)


def _has_company(context: Context) -> bool:
    """True if the document shows a company whose domain a host name can end with (_company_domain): the organisation of the sheet, the
    organisation of an e-mail address of the sheet, or a pooled company that a document of the domain names (common.companies_for)."""
    return sheet_organisation(context) is not None or _mailbox_domain(context) is not None or bool(companies_for(context))


def _company_label(rng: random.Random, context: Context) -> str:
    """The name of the organisation as one label without a hyphen: the first label of its domain (a tenant, a storage account)."""
    return _company_domain(rng, context).partition(".")[0].replace("-", "")


def _directory_domain(rng: random.Random, context: Context) -> str:
    """The DNS name of a company directory: 'corp.keller-logistik.example'."""
    domain = _company_domain(rng, context)
    return f"{rng.choice(DIRECTORY_LABELS)}.{domain}" if rng.random() < 0.5 else domain


def _idn_label(name: str) -> str | None:
    """The punycode domain label of a company name that needs one: 'Bäckerei Schmitt' -> 'xn--bckerei-schmitt-xhb'. None for a name whose
    label is ASCII ('ß' alone is written 'ss')."""
    label = "-".join([word for word in re.findall(r"[^\W\d_]+", name.lower()) if len(word) > 2][:2])
    encoded = label.encode("idna").decode() if label and not label.isascii() else ""
    return encoded if encoded.startswith("xn--") else None


def _has_idn_domain(context: Context) -> bool:
    """True if a pooled company whose name needs a punycode label can stand for the organisation of the document: the sheet names no
    organisation and shows no e-mail address of one."""
    return sheet_organisation(context) is None and _mailbox_domain(context) is None and any(map(_idn_label, own_companies(context)))


def _idn_domain(rng: random.Random, context: Context) -> str:
    """The internationalised domain of a company that stands for the organisation of the document, under the top-level domain of its ASCII domain."""
    company = rng.choice([company for company in own_companies(context) if _idn_label(company)])
    return f"{_idn_label(company)}.{organisation_domain(company, context.country).partition('.')[2]}"


# ---------- user names ----------


def _name_login(_rng: random.Random, context: Context) -> Shown:
    """The login of the person. Its style names the format: 'dotted' or 'initial + surname'."""
    login = _login(context)
    return Shown(login, format="dotted" if "." in login else "initial + surname")


def _numbered_login(rng: random.Random, _context: Context) -> str:
    return rng.choice("uaxmpe") + random_digits(rng, rng.choice((5, 6, 7)))


def _shell_prompt(rng: random.Random, context: Context) -> Shown:
    """The login in front of the machine name in a shell prompt. The end of the prompt is the cue."""
    cue, syntax = rng.choice(((":~$", "{value}@{host}:~$"), (":~/projects$", "{value}@{host}:~/projects$"), ("~]$", "[{value}@{host} ~]$")))
    return Shown(_login(context), syntax, cue, {"host": (_machine(rng, context), "hostname_internal_server")})


def _ssh_target(rng: random.Random, context: Context) -> Shown:
    host = rng.choice(((_machine(rng, context), "hostname_internal_server"), (LAN_ADDRESS(rng, context), "ipv4_private")))
    cue, syntax = rng.choice((("ssh", "ssh {value}@{host}"), ("ssh", "ssh -p 2222 {value}@{host}"), ("sftp", "sftp {value}@{host}")))
    return Shown(_login(context), syntax, cue, {"host": host})


def _domain_login(rng: random.Random, context: Context) -> str:
    domain = rng.choice(NETBIOS_DOMAINS)
    return f"{domain if rng.random() < 0.85 else domain.lower()}\\{_login(context)}"


def _ldap_uid(rng: random.Random, context: Context) -> Shown:
    """The login inside a distinguished name. The components of the company domain have no label."""
    components = ",".join(f"dc={label}" for label in _company_domain(rng, context).split("."))
    return Shown(_login(context), f"uid={{value}},ou={rng.choice(DIRECTORY_UNITS)},{components}", "uid")


def _home_path(system: str) -> Builder:
    """A builder of the login inside a home directory path. On Windows the profiles of half of the documents have capitals. The server of a share
    is a HOSTNAME piece."""

    def build(rng: random.Random, context: Context) -> Shown:
        login = _login(context)
        if system == "Windows" and _shared(context, "profile").random() < 0.5:
            login = ".".join(word.capitalize() for word in login.split("."))
        others = {"host": (_machine(rng, context), "hostname_internal_server")} if system == "share" else {}
        return Shown(login, rng.choice(HOME_PATHS[system]), others=others, whole=True)

    return build


INSTAGRAM = "instagram"  # the key of the generator that owns the Instagram handle of a person (_held)
INSTAGRAM_HANDLE_FORMATS = ("with platform cue",)  # the formats of social_handle that are the Instagram handle of the person


def _instagram_handle(rng: random.Random, context: Context) -> str:
    """The Instagram handle of the person. It is the first draw of the generator, so that the handle and the link of one person agree."""
    return _from_name(rng, context, ("{c}.{s}", "{g}.{f}", "{g}_{f}", "{g}{f}{y}", "{g}.{s}"))


def _platform_handle(rng: random.Random, context: Context) -> Shown:
    """The Instagram handle of the person behind the name of a platform."""
    handle, cue = _instagram_handle(rng, context), rng.choice(PLATFORM_CUES)
    return Shown(handle, f"{cue}: {{value}}", cue)


def _sheet_instagram_handle(context: Context) -> str | None:
    """The Instagram handle that the sheet already holds for the person, or None."""
    made = context.values.get("social_handle")
    return _sheet_string(context, "social_handle") if made is not None and made.format in INSTAGRAM_HANDLE_FORMATS else None


def _matrix_id(rng: random.Random, context: Context) -> str:
    """@localpart:server in lower case, on a public server or on the server of the organisation of the document."""
    server = rng.choice(MATRIX_SERVERS + ("",))
    return f"@{_from_name(rng, context, ('{g}', '{g}.{f}', '{i}{f}', '{g}_{f}'))}:{server or 'matrix.' + _company_domain(rng, context)}"


def _signal_username(rng: random.Random, context: Context) -> str:
    """A name of 3 to 32 letters, digits and '_', a dot and two or three digits (never 00)."""
    number = rng.choice((f"{rng.randint(1, 99):02d}", str(rng.randint(100, 999))))
    return f"{_from_name(rng, context, ('{g}', '{g}{j}', '{g}_{f}', '{i}{f}'))[:32].rstrip('_')}.{number}"


def _battle_tag(rng: random.Random, context: Context) -> str:
    """A name of 3 to 12 letters or digits that does not start with a digit, '#' and a number."""
    name = rng.choice((f"{rng.choice(HANDLE_ADJECTIVES).capitalize()}{rng.choice(HANDLE_NOUNS)}", rng.choice(GAME_NAMES) + rng.choice(GAME_NAMES).lower(),
                       _fold(context.person.given).capitalize() + rng.choice(HANDLE_NOUNS)))
    return f"{name[:12]}#{rng.choice(NONZERO)}{random_digits(rng, rng.choice((3, 4)))}"


def _console_name(rng: random.Random, context: Context) -> str:
    adjective, noun, number = rng.choice(HANDLE_ADJECTIVES), rng.choice(HANDLE_NOUNS), rng.randint(1, 99)
    return rng.choice((f"xX_{adjective}_{noun}_Xx", f"{adjective}_{noun}_{number}", f"{adjective.capitalize()}{noun.capitalize()}{number}",
                       f"The{adjective.capitalize()}{noun.capitalize()}", f"{noun}{_fold(context.person.given)}{context.person.birth.year % 100:02d}"))


def _game_name(rng: random.Random, _context: Context) -> str:
    first, second = rng.sample(GAME_NAMES, 2)
    return f"{first}{rng.choice(('_', '_', '', '-'))}{second}{rng.choice(('', '', str(rng.randint(1, 99))))}"


def _at_handle(rng: random.Random, context: Context) -> str:
    """A handle in the alphabet of X: letters, digits and '_', 15 characters at most."""
    if rng.random() < 0.3:
        return f"@{_word_handle(rng, ('_', ''))[:15]}"
    name = _from_name(rng, context, ("{g}_{s}", "{g}{f}", "{g}_{f}", "{i}{f}{y}", "{g}{j}{y}", "{G}{F}"))
    return f"@{name[:15].rstrip('_')}"


def _revolut_tag(rng: random.Random, context: Context) -> str:
    name = _from_name(rng, context, ("{g}{j}", "{g}{f}", "{i}{f}"))
    return f"@{name}{rng.choice(('', str(rng.randint(1, 99))))}"


# ---------- profile links and URLs ----------


def _linkedin(rng: random.Random, context: Context) -> str:
    suffix_length = rng.choice((0, 8, 8, 9))
    slug = _from_name(rng, context, ("{g}-{f}",)) + (f"-{token(rng, HEX, suffix_length)}" if suffix_length else "")
    prefix = rng.choice(("https://www.linkedin.com/in/", "https://www.linkedin.com/in/", "https://linkedin.com/in/", "linkedin.com/in/",
                         "www.linkedin.com/in/"))
    return f"{prefix}{slug}{rng.choice(('', '/'))}"


def _github(rng: random.Random, context: Context) -> str:
    login = _from_name(rng, context, ("{i}{f}", "{g}{f}", "{g}-{f}", "{i}{f}{y}", "{g}{j}{y}"))
    return f"{rng.choice(('https://github.com/', 'https://github.com/', 'github.com/'))}{login}"


def _instagram(rng: random.Random, context: Context) -> str:
    """The Instagram link of the person: with the handle of the sheet, or else with the handle that the person holds."""
    handle = _sheet_instagram_handle(context) or _instagram_handle(rng, context)
    return rng.choice(("instagram.com/{}", "www.instagram.com/{}", "https://www.instagram.com/{}/", "https://instagram.com/{}")).format(handle)


def _facebook(rng: random.Random, _context: Context) -> str:
    prefix = rng.choice(("https://www.facebook.com/", "https://www.facebook.com/", "facebook.com/", "https://m.facebook.com/"))
    return f"{prefix}profile.php?id=1000{random_digits(rng, 11)}"


def _xing(rng: random.Random, context: Context) -> str:
    given, family = "-".join(_ascii_words(context.person.given)), "-".join(_ascii_words(context.person.family))
    return f"https://www.xing.com/profile/{given}_{family}{rng.choice(('', '', str(rng.randint(2, 99))))}"


def _personal_domain(rng: random.Random, context: Context) -> str:
    name = _from_name(rng, context, ("{g}-{f}", "{g}{f}", "{i}{f}"))
    return f"{rng.choice(('https://www.', 'https://', 'www.', 'https://www.'))}{name}.{_tld(rng, context)}"


def _staff_page(rng: random.Random, context: Context) -> str:
    name = _from_name(rng, context, ("{i}.{f}", "{g}.{f}", "{g}-{f}", "{i}{f}"))
    return f"https://{rng.choice(('', 'www.'))}{_company_domain(rng, context)}/{rng.choice(STAFF_WORDS[context.lang])}/{name}"


def _site_page(prefixes: tuple[str, ...], styles: tuple[str, ...]) -> Callable[[random.Random, Context], str]:
    """A builder of the page of the sheet person on a link, payment or booking site."""

    def build(rng: random.Random, context: Context) -> str:
        return f"{rng.choice(prefixes)}{_from_name(rng, context, styles)}"

    return build


def _user_path(rng: random.Random, context: Context) -> str:
    host = f"{rng.choice(('app.', 'my.', 'portal.', ''))}{_company_domain(rng, context)}"
    return f"https://{host}/{rng.choice(USER_PATHS)}/{_login(context)}{rng.choice(('', '/' + rng.choice(USER_PAGES)))}"


def _record_path(rng: random.Random, context: Context) -> str:
    """The page of a record in a system of the organisation. The collection is one that a system of the domain of the document holds."""
    collection, page, _domains = rng.choice([path for path in RECORD_PATHS if not path[2] or not context.domain or context.domain in path[2]])
    return f"https://{_company_domain(rng, context)}/{collection}/{rng.choice(NONZERO)}{random_digits(rng, rng.choice((4, 5, 6)))}/{page}"


def _user_query(rng: random.Random, context: Context) -> str:
    return f"https://{_company_domain(rng, context)}/{rng.choice(ACCOUNT_PAGES)}?{rng.choice(USER_PARAMETERS)}={_login(context)}"


def _page_url(rng: random.Random, context: Context) -> str:
    prefix = rng.choice(("https://www.", "https://www.", "https://", "http://www."))
    return f"{prefix}{_company_domain(rng, context)}/{rng.choice(PAGE_WORDS[context.lang])}{rng.choice(('', '', '/', '.html'))}"


def _bare_url(rng: random.Random, context: Context) -> str:
    domain, page = _company_domain(rng, context), rng.choice(PAGE_WORDS[context.lang])
    return rng.choice((f"www.{domain}", f"www.{domain}/{page}", f"{domain}/{page}"))


def _query_url(rng: random.Random, context: Context) -> str:
    word, page = _fold(rng.choice(PASSPHRASE_WORDS[context.lang])), rng.choice(PAGE_WORDS[context.lang])
    query = rng.choice((f"{SEARCH_WORDS[context.lang]}?q={word}", f"{page}?page={rng.randint(2, 40)}", f"{page}?id={random_digits(rng, 4)}",
                        f"{page}?lang={context.lang}", f"{SEARCH_WORDS[context.lang]}?q={word}&page={rng.randint(2, 9)}"))
    return f"https://{rng.choice(('www.', ''))}{_company_domain(rng, context)}/{query}"


# ---------- IP and MAC addresses ----------


def _public_ipv4(rng: random.Random, _context: Context) -> str:
    """A public address. A minority comes from the documentation ranges of RFC 5737."""
    if rng.random() < DOCUMENTATION_SHARE:
        return f"{rng.choice(('192.0.2', '198.51.100', '203.0.113'))}.{rng.randint(1, 254)}"
    while True:
        address = ipaddress.IPv4Address(rng.getrandbits(32))
        if address.is_global and not address.is_multicast and str(address) not in taxonomy.NEVER_LABELLED_ADDRESSES:
            return str(address)


# Private block -> the prefix lengths of the network of one site inside it (a company network, a home network, the range of a carrier).
SITE_PREFIXES = {"10.0.0.0/8": (16, 16, 20, 24), "172.16.0.0/12": (16, 20, 24), "192.168.0.0/16": (24, 24, 24, 23, 22), "100.64.0.0/10": (22, 24)}


def _site_generator(context: Context, key: str) -> random.Random:
    """A generator that gives the same draws for every value and every row of one sheet: its seed holds only what a sheet has once (the
    document type, the country, the date, the styles). The organisation is not in it: a sheet can get its organisation between two values."""
    return random.Random(f"{key} {context.country} {context.today.isoformat()} {context.document_type} {context.layout} {context.label_style} "
                         f"{context.date_style} {context.english_keys}")


def _site(rng: random.Random, context: Context, key: str) -> random.Random:
    """The generator of a choice that is one for the whole site of a document (its network, the naming of its servers, its service
    accounts): on a sheet the same for every value and every row, outside a sheet the generator of the value."""
    return _site_generator(context, key) if context.document_type else rng


def _site_network(rng: random.Random, context: Context, block: str) -> ipaddress.IPv4Network:
    """The network of the site of the document inside a private block: every private address of the block lies in it."""
    own, whole = _site(rng, context, f"site network {block}"), ipaddress.IPv4Network(block)
    prefix = own.choice(SITE_PREFIXES[block])
    return ipaddress.IPv4Network((int(whole.network_address) + (own.randrange(2 ** (prefix - whole.prefixlen)) << (32 - prefix)), prefix))


def _private_ipv4(network: str) -> Callable[[random.Random, Context], str]:
    """A builder of a host address inside a private network: inside the network of the site, for a block of SITE_PREFIXES."""

    def build(rng: random.Random, context: Context) -> str:
        hosts = _site_network(rng, context, network) if network in SITE_PREFIXES else ipaddress.IPv4Network(network)
        while True:
            address = hosts[rng.randrange(1, hosts.num_addresses - 1)]
            if address.packed[3] not in (0, 255):
                return str(address)

    return build


LAN_ADDRESS = _private_ipv4("10.0.0.0/8")


def _private_cidr(rng: random.Random, context: Context) -> Shown:
    """A private subnet in CIDR form: the network address is the value, the prefix length stands behind it. On a sheet it is the network
    of the site, so that the addresses of the same block of the document lie inside it."""
    network = _site_network(rng, context, rng.choice(PRIVATE_NETWORKS))
    return Shown(str(network.network_address), f"{{value}}/{network.prefixlen}")


def _ipv6_case(rng: random.Random, address: str) -> str:
    return address.upper() if rng.random() < 0.1 else address


def _full_ipv6(rng: random.Random, _context: Context) -> str:
    """A global address with all 8 groups: leading zeros dropped as people write them, or kept."""
    while True:
        groups = [int(rng.choice(IPV6_PREFIXES), 16)] + [rng.getrandbits(16) for _ in range(7)]
        if ipaddress.IPv6Address(":".join(f"{group:x}" for group in groups)).is_global:  # 2001::/16 holds special blocks
            width = rng.choice(("x", "x", "x", "04x"))
            return _ipv6_case(rng, ":".join(format(group, width) for group in groups))


def _documentation_ipv6(rng: random.Random, _context: Context) -> str:
    """A compressed address of 2001:db8::/32."""
    middle = "".join(f":{rng.getrandbits(16):x}" for _ in range(rng.randint(0, 2)))
    tail = ":".join(f"{rng.randint(1, 0xFFFF):x}" for _ in range(rng.randint(1, 2)))
    return _ipv6_case(rng, f"2001:db8{middle}::{tail}")


def _ipv6_with_port(rng: random.Random, context: Context) -> Shown:
    """The address between square brackets, with a port: brackets and port stand around the value."""
    return Shown(rng.choice((_full_ipv6, _documentation_ipv6))(rng, context), f"[{{value}}]:{rng.choice(PORTS)}")


def _link_local_ipv6(rng: random.Random, _context: Context) -> Shown:
    """A link-local address made from a MAC address (EUI-64). The interface stands behind it as its zone."""
    mac = _mac_bytes(rng, local=False)
    groups = ((mac[0] ^ 2) << 8 | mac[1], mac[2] << 8 | 0xFF, 0xFE00 | mac[3], mac[4] << 8 | mac[5])
    return Shown(f"fe80::{':'.join(f'{group:x}' for group in groups)}", f"{{value}}%{rng.choice(INTERFACES)}")


def _mac_bytes(rng: random.Random, local: bool) -> bytes:
    """48 bits of a unicast address. Bit 0x02 of the first byte says 'locally administered' (a randomised address)."""
    if not local and rng.random() < DOCUMENTATION_SHARE:
        return bytes.fromhex("00005e0053") + rng.randbytes(1)
    first = rng.randrange(1, 64) << 2 | (2 if local else 0)
    return bytes([first]) + rng.randbytes(5)


def _mac(separator: str, upper_share: float, local: bool = False) -> Callable[[random.Random, Context], str]:
    """A builder of a MAC address written in pairs."""

    def build(rng: random.Random, _context: Context) -> str:
        text = _mac_bytes(rng, local).hex(separator)
        return text.upper() if rng.random() < upper_share else text

    return build


def _cisco_mac(rng: random.Random, _context: Context) -> str:
    return in_groups(_mac_bytes(rng, local=False).hex(), 4, ".")


# ---------- device and online identifiers ----------


def _imei_body(rng: random.Random) -> str:
    """The 14 digits before the check digit: type code (8 digits) and serial number (6 digits)."""
    return rng.choice(IMEI_BODIES) + random_digits(rng, 12)


def _imei(rng: random.Random, _context: Context) -> str:
    body = _imei_body(rng)
    return body + luhn_digit(body)


def _grouped_imei(rng: random.Random, context: Context) -> str:
    imei = _imei(rng, context)
    return rng.choice("- ").join((imei[:2], imei[2:8], imei[8:14], imei[14]))


def _meid(rng: random.Random, _context: Context) -> str:
    """14 hexadecimal digits; the first two are A0 or higher."""
    return rng.choice("ABCDEF") + token(rng, UPPER_HEX, 13)


def _imsi(country: str) -> Callable[[random.Random, Context], str]:
    """A builder of a subscriber identity of a network of the country: mobile country code, network code, subscriber number, 15 digits."""
    country_code, _calling_code, networks = NETWORKS[country]

    def build(rng: random.Random, _context: Context) -> str:
        network = rng.choice(networks)
        return country_code + network + random_digits(rng, 12 - len(network))

    return build


def _iccid(country: str) -> Callable[[random.Random, Context], str]:
    """A builder of a SIM card number of the country: 89, the country calling code, the network code as issuer, the account number and a Luhn digit."""
    _country_code, calling_code, networks = NETWORKS[country]

    def build(rng: random.Random, _context: Context) -> str:
        start = f"89{calling_code}{rng.choice(networks)}"
        body = start + random_digits(rng, ICCID_LENGTHS.get(country, 19) - 1 - len(start))
        number = body + luhn_digit(body)
        return in_groups(number, 4, " ") if rng.random() < 0.25 else number

    return build


def _eid(rng: random.Random, _context: Context) -> str:
    """32 digits: 89, country code and issuer of the chip maker, 22 digits, and two check digits that make the number 1 modulo 97."""
    body = f"89{rng.choice(EID_ISSUERS)}{random_digits(rng, 22)}"
    return f"{body}{98 - int(body + '00') % 97:02d}"


def _prefixed_asset_tag(rng: random.Random, _context: Context) -> str:
    department = rng.choice(ASSET_DEPARTMENTS + ("",))
    return f"{department}{'-' if department else ''}{rng.choice(ASSET_KINDS)}-{random_digits(rng, rng.choice((5, 6)))}"


def _labelled_asset_tag(rng: random.Random, _context: Context) -> str:
    """The number after an asset label: five or six digits, most with leading zeros as on a printed tag."""
    return f"{rng.choice(('00', '00', '0', ''))}{rng.choice(NONZERO)}{random_digits(rng, rng.choice((4, 5)))}"


def _dated_asset_tag(rng: random.Random, context: Context) -> str:
    return f"{context.today.year - rng.randrange(7)}-{random_digits(rng, 5)}"


def _android_id(rng: random.Random, _context: Context) -> str:
    """A 64-bit number as 16 hexadecimal digits. Never the id that one faulty firmware gave to every device."""
    while True:
        value = token(rng, HEX, 16)
        if value not in taxonomy.NEVER_LABELLED_CONSTANTS:
            return value


def _analytics_cookie(rng: random.Random, context: Context) -> str:
    """GA1, the domain depth, a random number and the Unix time of the first visit."""
    return f"GA1.{rng.choice('123')}.{rng.randrange(10 ** 8, 2 * 10 ** 9)}.{_seconds_before(rng, context, 700)}"


def _meta_cookie(rng: random.Random, context: Context) -> str:
    """fb, the subdomain index, the creation time in milliseconds and a random number."""
    return f"fb.{rng.choice('112')}.{_seconds_before(rng, context, 90)}{random_digits(rng, 3)}.{rng.randrange(10 ** 8, 2 * 10 ** 9)}"


# ---------- codes of a phone line ----------


def _activation_code(rng: random.Random, _context: Context) -> str:
    """The activation code of an eSIM: LPA:1$, the address of the operator's server, $ and a matching id."""
    matching = "-".join(token(rng, UPPER_ALNUM, size) for size in rng.choice(((2, 6, 6), (5, 5, 5, 5), (4, 4, 4, 4, 4))))
    return f"LPA:1${rng.choice(SMDP_HOSTS)}${matching}"


def _french_mobile(context: Context) -> str | None:
    """The French mobile number of the sheet as 10 digits, or None when the sheet has none."""
    digits = re.sub(r"\D", "", _sheet_string(context, "phone_fr") or "")
    national = f"0{digits[-9:]}"
    return national if len(digits) in (10, 11) and national[1] in "67" else None


def _rio(rng: random.Random, context: Context) -> str:
    """The RIO of the mobile line of the sheet: operator, E or P, contract, and a key of 3 characters over these 9 characters and the phone number."""
    body = f"{rng.choice(RIO_OPERATORS)}{rng.choice('PPPE')}{token(rng, UPPER_ALNUM, 6)}"
    sums = [0, 0, 0]
    for char in body + _french_mobile(context):
        sums = [(factor * total + RIO_ORDER.index(char)) % 37 for factor, total in zip((1, 2, 4), sums, strict=True)]
    return body + "".join(RIO_ORDER[total] for total in sums)


# ---------- passwords ----------


def _chosen_word(rng: random.Random, context: Context) -> str:
    """A word that a person puts in a password: a common word of the language, or the own given name."""
    given = _fold(context.person.given).capitalize()
    if len(given) >= 4 and rng.random() < 0.2:
        return given
    return rng.choice(PASSWORD_WORDS[context.lang])


def _chosen_number(rng: random.Random, context: Context) -> str:
    """Digits that a person puts in a password: the birth year or day, a recent year, or a short run."""
    birth = context.person.birth
    return rng.choice((str(birth.year), str(birth.year), f"{birth.year % 100:02d}", f"{birth.day:02d}{birth.month:02d}",
                       str(context.today.year - rng.randrange(4)), "123", "1234", str(rng.randint(1, 99)), random_digits(rng, 3)))


def _chosen_password(rng: random.Random, context: Context) -> str:
    word = _chosen_word(rng, context)
    symbol = rng.choice(("!", "!", "?", "#", "*", "$", ".", "+", "@", ""))
    return f"{word.lower() if rng.random() < 0.2 else word}{_chosen_number(rng, context)}{symbol}"


def _german_password(rng: random.Random, context: Context) -> str:
    """The German habit of the example: word, symbol, year."""
    return f"{_chosen_word(rng, context)}{rng.choice('#!@_-.')}{rng.choice((context.person.birth.year, context.today.year - rng.randrange(4)))}"


def _leet_password(rng: random.Random, context: Context) -> str:
    word = _chosen_word(rng, context).translate(str.maketrans("aeio", "4310"))
    number = _chosen_number(rng, context)
    return f"{word}{rng.choice(('!', number, number + '!'))}"


def _keyboard_walk(rng: random.Random, context: Context) -> str:
    walk = rng.choice(KEYBOARD_WALKS[KEYBOARDS.get(context.country, "qwerty")])
    return f"{walk.capitalize() if rng.random() < 0.2 else walk}{rng.choice(('', '', '123', '1234', '12345', '1', '!', '123!'))}"


def _random_password(rng: random.Random, extra: str, shortest: int = 12, longest: int = 20) -> str:
    """A random password that starts and ends with a letter or digit; `extra` are the other characters it may hold. It never
    holds '%' in front of two hexadecimal digits: it would look percent-encoded."""
    while True:
        password = token(rng, ALNUM, 1) + token(rng, ALNUM + extra, rng.randint(shortest, longest) - 2) + token(rng, ALNUM, 1)
        if not PERCENT_CODE.search(password):
            return password


def _in_url(context: Context, secret: str) -> str:
    """A secret as it stands inside a URL. Where the layout writes the URL (outside a field or a cell) it is percent-encoded;
    in a field or a cell the secret stands alone, as it is typed."""
    return secret if context.field or context.cell else urllib.parse.quote(secret, safe="")


def _service_password(rng: random.Random, context: Context, extra: str) -> str:
    """The password of a service account: random, or chosen by a person."""
    return _chosen_password(rng, context) if rng.random() < CHOSEN_PASSWORD_SHARE else _random_password(rng, extra)


def _internal_host(rng: random.Random, context: Context) -> tuple[str, str]:
    """The server of a connection string, as a labelled piece. Its name ends with the domain of the company only when the document has one."""
    names = (_server_fqdn, _windows_server, _machine) if _has_company(context) else (_windows_server, _machine)
    return rng.choice(names)(rng, context), "hostname_internal_server"


@dataclass(frozen=True)
class FileNames:
    """The names without a label that a log, a configuration file or a program file of one document shows beside its labelled values."""

    service_accounts: tuple[str, ...]  # the logins of services: no person, so no label ("svc_app", "postgres")
    databases: tuple[str, ...]
    variables: tuple[str, ...]  # the environment variables of the services of the site: host, port and login of each one


def _file_names(own: random.Random, domain: str) -> FileNames:
    services = ["db", *own.sample(DOMAIN_SERVER_ROLES.get(domain, SERVER_ROLES[1:]), 2)]
    variables = tuple(f"{service.upper()}_{setting}" for service in services for setting in ("HOST", "PORT", "USER"))
    return FileNames(tuple(own.sample(SERVICE_LOGINS, 3)), tuple(own.sample(DATABASES, 2)), (*variables, "DB_NAME", "LOG_LEVEL"))


def file_names(context: Context) -> FileNames:
    """The service accounts, the databases and the environment variables of the site of the document of a sheet (see "One site" in the
    module text). The services are the database and two systems of the domain of the document (DOMAIN_SERVER_ROLES), else two of the
    usual ones."""
    return _file_names(_site_generator(context, "file names"), context.domain)


def _service_login(rng: random.Random, context: Context) -> str:
    return rng.choice(_file_names(_site(rng, context, "file names"), context.domain).service_accounts)


def _database(rng: random.Random, context: Context) -> str:
    return rng.choice(_file_names(_site(rng, context, "file names"), context.domain).databases)


def _uri_connection(rng: random.Random, context: Context) -> Shown:
    scheme, port = rng.choice((("postgresql", 5432), ("postgres", 5432), ("mysql", 3306), ("mongodb", 27017), ("redis", 6379), ("amqp", 5672)))
    syntax = f"{scheme}://{_service_login(rng, context)}:{{value}}@{{host}}:{port}/{_database(rng, context)}"
    return Shown(_in_url(context, _service_password(rng, context, "@:/#?&+!$")), syntax, others={"host": _internal_host(rng, context)})


def _ado_connection(rng: random.Random, context: Context) -> Shown:
    login, database = _service_login(rng, context), _database(rng, context)
    syntax = rng.choice((f"Server={{host}};Database={database};User ID={login};Password={{value}};",
                         f"Data Source={{host}};Initial Catalog={database};User Id={login};Pwd={{value}};"))
    return Shown(_service_password(rng, context, "!#$%*+-_@"), syntax, others={"host": _internal_host(rng, context)})


def _jdbc_connection(rng: random.Random, context: Context) -> Shown:
    scheme, port = rng.choice((("postgresql", 5432), ("mysql", 3306), ("mariadb", 3306)))
    syntax = f"jdbc:{scheme}://{{host}}:{port}/{_database(rng, context)}?user={_service_login(rng, context)}&password={{value}}"
    return Shown(_in_url(context, _service_password(rng, context, "@:/#?&+!$")), syntax, others={"host": _internal_host(rng, context)})


def _curl_password(rng: random.Random, context: Context) -> Shown:
    """The password behind the login of the person in a download command. The login and the URL are labelled pieces."""
    cue, syntax = rng.choice((("-u", "curl -u {login}:{value} {url}"), ("--user", "curl --user {login}:{value} {url}"),
                              ("--password", "wget --user={login} --password={value} {url}")))
    url = f"https://api.{_company_domain(rng, context)}/{rng.choice(API_PATHS)}"
    return Shown(_service_password(rng, context, "!#%+-_"), syntax, cue, {"login": (_login(context), "login_name"), "url": (url, "url_public")})


def _glued_password(rng: random.Random, context: Context) -> Shown:
    """The password glued to '-p' behind a service account. Code inserts the command: no boundary stands in front of the password."""
    login, database = _service_login(rng, context), _database(rng, context)
    syntax = rng.choice((f"mysql -u {login} -p{{value}}", f"mysql -u {login} -p{{value}} {database}", f"mysqldump -u {login} -p{{value}} {database}"))
    return Shown(_service_password(rng, context, "#%+-_"), syntax, "-p", insert=True)


def _url_password(rng: random.Random, context: Context) -> Shown:
    """The password inside the address of a repository in a git command. The login and the address behind the '@' are labelled pieces."""
    site = f"git.{_company_domain(rng, context)}/{rng.choice(REPOSITORIES)}.git"
    syntax = rng.choice(("git clone https://{login}:{value}@{site}", "git remote set-url origin https://{login}:{value}@{site}", "git push https://{login}:{value}@{site}"))
    password = _in_url(context, _service_password(rng, context, "@:/#!$"))
    return Shown(password, syntax, "git", {"login": (_login(context), "login_name"), "site": (site, "url_public")})


def _netrc_password(rng: random.Random, context: Context) -> Shown:
    others = {"host": (f"api.{_company_domain(rng, context)}", "domain_name"), "login": (_login(context), "login_name")}
    return Shown(_service_password(rng, context, "!#%+-_"), "machine {host} login {login} password {value}", "password", others)


def _grouped_password(rng: random.Random, _context: Context) -> str:
    return "-".join(token(rng, ALNUM, size) for size in rng.choice(((4, 4, 4, 4), (3, 4, 4, 4), (6, 6, 6), (5, 5, 5, 5))))


def _passphrase(separators: str) -> Callable[[random.Random, Context], str]:
    """A builder of a passphrase of 4 to 6 different words of the language."""

    def build(rng: random.Random, context: Context) -> str:
        words = rng.sample(PASSPHRASE_WORDS[context.lang], rng.randint(4, 6))
        case = rng.choice((str, str, str.lower, str.capitalize))
        return rng.choice(separators).join(case(word) for word in words)

    return build


def _welcome_password(rng: random.Random, context: Context) -> str:
    """The temporary password of a help desk: a welcome word, the year or a run of digits, sometimes '!'."""
    number = rng.choice((str(context.today.year), str(context.today.year), "123", "1234", "1", random_digits(rng, 2), random_digits(rng, 4)))
    return f"{rng.choice(WELCOME_WORDS[context.lang])}{number}{rng.choice(('', '', '!', '#', '.'))}"


def _numbered_password(rng: random.Random, context: Context) -> str:
    return f"{rng.choice(TEMPORARY_WORDS[context.lang])}{rng.choice(('#', '#', '-', '_', '@', ''))}{random_digits(rng, rng.choice((4, 4, 6)))}"


ROUTER_KEYS = (
    _shaped((UPPER_HEX, (4,)), "-", (UPPER_HEX, (4,)), "-", (UPPER_HEX, (4,)), "-", (UPPER_HEX, (4,))),
    _shaped((UPPER_HEX, (26,))),
    _shaped((DIGITS, (4,)), " ", (DIGITS, (4,)), " ", (DIGITS, (4,)), " ", (DIGITS, (4,)), " ", (DIGITS, (4,))),
    _shaped((DIGITS, (20,))),
    _shaped((LOWER_ALNUM, (10, 12, 16))),
    _shaped((UPPER_ALNUM, (12, 13))),
)


def _router_key(rng: random.Random, context: Context) -> str:
    return rng.choice(ROUTER_KEYS)(rng, context)


def _home_wifi_key(rng: random.Random, context: Context) -> str:
    separator = rng.choice(("-", "-", "_", ""))
    return separator.join((rng.choice(HOME_WORDS[context.lang]), _fold(context.person.family), str(context.today.year - rng.randrange(12))))


def _cisco_type7(seed: int, password: str) -> str:
    """The Cisco type 7 encoding: two digits of the start position, then each character XOR the public key, in hex."""
    return f"{seed:02d}" + "".join(f"{ord(char) ^ ord(CISCO_TYPE7_KEY[(seed + index) % len(CISCO_TYPE7_KEY)]):02X}" for index, char in enumerate(password))


def _cisco_secret(rng: random.Random, _context: Context) -> str:
    return _cisco_type7(rng.randrange(16), token(rng, ALNUM, rng.randint(5, 12)))


def _wifi_qr(rng: random.Random, context: Context) -> Shown:
    """The key inside the QR payload of the network of the sheet. The network name is a labelled piece."""
    return Shown(token(rng, ALNUM, rng.choice((10, 12, 16))), "WIFI:T:WPA;S:{ssid};P:{value};;", "WIFI:", {"ssid": (context.values["wifi_ssid"].value, "wifi_ssid")})


# ---------- keys and tokens ----------


def _base62(number: int, length: int) -> str:
    text = ""
    while number:
        number, remainder = divmod(number, 62)
        text = BASE62[remainder] + text
    return text.rjust(length, "0")


def _github_token(rng: random.Random, _context: Context) -> str:
    """ghp_ + 30 random characters + the CRC32 of these 30 characters in Base62 (6 characters)."""
    body = token(rng, ALNUM, 30)
    return f"ghp_{body}{_base62(zlib.crc32(body.encode()), 6)}"


def _discord_token(rng: random.Random, _context: Context) -> str:
    """The Base64 of the numeric id of the bot (so it starts M, N or O), a time part and a signature part."""
    bot_id = _b64url(str(rng.randrange(10 ** 17, 10 ** 19)).encode())
    return f"{bot_id}.{token(rng, URL_SAFE, 6)}.{token(rng, URL_SAFE, rng.choice((27, 38)))}"


def _teams_webhook(rng: random.Random, context: Context) -> str:
    tenant = _company_label(rng, context)
    return f"https://{tenant}.webhook.office.com/webhookb2/{uuid4(rng)}@{uuid4(rng)}/IncomingWebhook/{token(rng, HEX, 32)}/{uuid4(rng)}"


def _json64(data: dict) -> str:
    return _b64url(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode())


def _jwt(rng: random.Random, context: Context) -> str:
    """A token whose header and payload are real JSON about the sheet person at the date of the document; the signature is random."""
    algorithm, signature_size = rng.choice((("HS256", 32), ("RS256", 256), ("ES256", 64)))
    moment = datetime.datetime.combine(context.today, datetime.time(rng.randrange(24), rng.randrange(60)), datetime.UTC)
    issued = int(moment.timestamp())
    payload = {"sub": rng.choice((f"u-{random_digits(rng, 5)}", uuid4(rng), _login(context))), "iat": issued, "exp": issued + rng.choice((900, 3600, 86400))}
    email = _sheet_string(context, "email_address_personal")
    email = email and written_address(email, context.lang)  # a token holds the address itself, also where the sheet says it in words
    claim = rng.choice(("", "iss", "name") + (("email",) if email else ()))
    if claim == "iss":  # the issuer is the organisation of the document: its domain is made only for a token that names it
        payload["iss"] = f"https://auth.{_company_domain(rng, context)}"
    elif claim == "name":
        payload["name"] = f"{context.person.given} {context.person.family}"
    elif claim == "email":
        payload["email"] = email
    return ".".join((_json64({"alg": algorithm, "typ": "JWT"}), _json64(payload), _b64url(rng.randbytes(signature_size))))


def _basic_auth(_rng: random.Random, context: Context) -> str:
    """The Base64 of login:password: the login and the chosen password of the sheet, or those that the person holds when the sheet has none."""
    login = _sheet_string(context, "login_name") or _login(context)
    password = _sheet_string(context, "password_human_chosen") or _chosen_password(owned(context.person, "password"), context)
    return _b64(f"{login}:{password}".encode())


def _reset_link(rng: random.Random, context: Context) -> Shown:
    host = f"{rng.choice(('app', 'my', 'account', 'portal', 'www'))}.{_company_domain(rng, context)}"
    path = rng.choice(("reset", "reset-password", "password/reset", "account/recover", "auth/reset"))
    return Shown(token(rng, HEX, rng.choice((32, 40, 64))), f"https://{host}/{path}?token={{value}}", "token")


def _signed_url(rng: random.Random, context: Context) -> Shown:
    """The signature of a link to a stored file, alone or at the end of the whole link."""
    bucket = _company_domain(rng, context).partition(".")[0]
    host = f"{bucket}.s3.{rng.choice(CLOUD_REGIONS)}.amazonaws.com"
    link = f"https://{host}/{rng.choice(STORED_FILES)}?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Expires={rng.choice((900, 3600, 86400))}"
    return Shown(token(rng, HEX, 64), rng.choice((f"{link}&X-Amz-Signature={{value}}", "&X-Amz-Signature={value}")), "X-Amz-Signature")


def _azure_sas(rng: random.Random, context: Context) -> Shown:
    account = _company_label(rng, context)[:24]
    link = f"https://{account}.blob.core.windows.net/{rng.choice(STORED_FILES)}?sp=r&sr=b"
    return Shown(_in_url(context, _b64(rng.randbytes(32))), rng.choice((f"{link}&sig={{value}}", "&sig={value}")), "sig=")


def _invite_link(rng: random.Random, context: Context) -> Shown:
    host = f"{rng.choice(('chat', 'meet', 'app', 'team', 'join'))}.{_company_domain(rng, context)}"
    return Shown(token(rng, ALNUM, rng.choice((8, 10, 12, 16, 22))), f"https://{host}/invite/{{value}}", "invite")


def _gift_card_code(rng: random.Random, _context: Context) -> str:
    return "-".join(token(rng, UNAMBIGUOUS, size) for size in rng.choice(((4, 4, 4, 4), (4, 6, 4))))


def _totp_seed(rng: random.Random, _context: Context, lengths: tuple[int, ...] = TOTP_SEED_LENGTHS) -> str:
    """The seed of a one-time-password generator in Base32, without padding. Never the secret of the documentation."""
    while True:
        seed = token(rng, BASE32, rng.choice(lengths))
        if seed not in taxonomy.NEVER_LABELLED_CONSTANTS:
            return seed


def _otpauth_uri(rng: random.Random, context: Context) -> Shown:
    """The seed as the secret parameter of an otpauth URI. The account in the label is the login of the person, a labelled piece; the issuer
    is the organisation of the document."""
    issuer = _company_label(rng, context)
    tail = rng.choice(("", "", "&digits=6&period=30", "&algorithm=SHA1&digits=6&period=30"))
    return Shown(_totp_seed(rng, context), f"otpauth://totp/{issuer}:{{login}}?secret={{value}}&issuer={issuer}{tail}", "secret=",
                 {"login": (_login(context), "login_name")})


def _setup_key(rng: random.Random, context: Context) -> str:
    """The seed as an authenticator app shows it for typing: lower case, in whole groups of four."""
    return in_groups(_totp_seed(rng, context, tuple(length for length in TOTP_SEED_LENGTHS if length % 4 == 0)).lower(), 4, " ")


# The first digit of a GTIN-14 (the indicator). The digit 9 marks a trade item of variable measure (meat by weight), which no device is
# (https://www.gs1uk.org/how-to-barcode-variable-measure-items, read on 2026-11-26).
FIXED_MEASURE = "012345678"


def _gs1_digit(body: str) -> str:
    """The check digit of a GS1 key: the digits from the right have the weights 3, 1, 3, ..."""
    return str(-sum(int(digit) * (3 if index % 2 == 0 else 1) for index, digit in enumerate(reversed(body))) % 10)


def _udi(production_date: bool) -> Callable[[random.Random, Context], str]:
    """A builder of the unique device identifier of one device in the GS1 form: (01) the GTIN of the model, then the production date (11)
    or the expiry date (17) and the lot (10), then the serial number (21). The dates are YYMMDD: made before the document, valid after it."""

    def build(rng: random.Random, context: Context) -> str:
        body = token(rng, FIXED_MEASURE, 1) + random_digits(rng, 12)
        serial = token(rng, UPPER_ALNUM, rng.randint(6, 10))
        if production_date:
            made = context.today - datetime.timedelta(days=rng.randint(60, 1800))
            return f"(01){body}{_gs1_digit(body)}(11){made:%y%m%d}(21){serial}"
        expiry = context.today + datetime.timedelta(days=rng.randint(200, 1800))
        lot = f"{token(rng, string.ascii_uppercase, rng.randint(1, 2))}{random_digits(rng, rng.randint(4, 6))}"
        return f"(01){body}{_gs1_digit(body)}(17){expiry:%y%m%d}(10){lot}(21){serial}"

    return build


# ---------- private keys ----------


def _rsa_key(rng: random.Random) -> bytes:
    """Bytes with the DER frame of a PKCS#1 RSA key of 2048 bits (version, modulus, public exponent) and random numbers.

    The length is that of a real key (1190 to 1193 bytes), so the Base64 starts 'MIIEo' or 'MIIEp' as real keys do.
    """
    modulus = bytes([rng.randrange(128, 256)]) + rng.randbytes(255)
    body = bytes.fromhex("0201000282010100") + modulus + bytes.fromhex("0203010001") + rng.randbytes(rng.randint(917, 920))
    return b"\x30\x82" + len(body).to_bytes(2, "big") + body


def _pkcs8_key(rng: random.Random) -> bytes:
    """The RSA key inside the PKCS#8 frame, as in a 'PRIVATE KEY' block (its Base64 starts 'MIIEv')."""
    inner = _rsa_key(rng)
    body = bytes.fromhex("020100300d06092a864886f70d01010105000482") + len(inner).to_bytes(2, "big") + inner
    return b"\x30\x82" + len(body).to_bytes(2, "big") + body


def _ec_key(rng: random.Random) -> bytes:
    """Bytes with the DER frame of a P-256 key: 32 random bytes of private key and 64 of public point."""
    return bytes.fromhex("30770201010420") + rng.randbytes(32) + bytes.fromhex("a00a06082a8648ce3d030107a14403420004") + rng.randbytes(64)


PEM_KEYS = (("RSA PRIVATE KEY", _rsa_key), ("PRIVATE KEY", _pkcs8_key), ("EC PRIVATE KEY", _ec_key))


def _armor(label: str, lines: list[str]) -> str:
    """A key block: the BEGIN line, the body lines, the matching END line."""
    return "\n".join((f"{DASHES}BEGIN {label}{DASHES}", *lines, f"{DASHES}END {label}{DASHES}"))


def _pem(label: str, data: bytes, width: int = 64) -> str:
    return _armor(label, in_groups(_b64(data), width, "\n").split("\n"))


def _pem_block(rng: random.Random, _context: Context) -> str:
    """A PEM block. A minority is cut after its first lines, as people paste a key into a ticket or a chat."""
    label, key = rng.choice(PEM_KEYS)
    lines = _pem(label, key(rng)).split("\n")
    if len(lines) > 8 and rng.random() < CUT_KEY_SHARE:
        lines = lines[:rng.randint(3, 6)]
    return "\n".join(lines)


def _json_pem(rng: random.Random, _context: Context) -> str:
    """The block of a service-account file: one line, with each line break written as backslash + n."""
    return _pem("PRIVATE KEY", _pkcs8_key(rng)).replace("\n", "\\n")


def _escaped_pem(rng: random.Random, _context: Context) -> str:
    """A PEM block on one line, as a variable or a string of a settings file holds it: each line break is written as backslash + n."""
    label, key = rng.choice(PEM_KEYS)
    return _pem(label, key(rng)).replace("\n", "\\n")


def _bech32(prefix: str, data: bytes) -> str:
    """Bech32 (BIP-173) of the bytes under a lower-case prefix, in lower case: the data in groups of 5 bits, then 6 characters of checksum."""
    size = (len(data) * 8 + 4) // 5 * 5
    bits = int.from_bytes(data, "big") << size - len(data) * 8
    groups = [bits >> shift & 31 for shift in range(size - 5, -1, -5)]
    checksum = 1
    for value in [ord(char) >> 5 for char in prefix] + [0] + [ord(char) & 31 for char in prefix] + groups + [0] * 6:
        top = checksum >> 25
        checksum = (checksum & 0x1FFFFFF) << 5 ^ value
        for index, generator in enumerate(BECH32_GENERATOR):
            if top >> index & 1:
                checksum ^= generator
    checksum ^= 1
    return f"{prefix}1{''.join(BECH32[value] for value in groups + [checksum >> 5 * (5 - index) & 31 for index in range(6)])}".lower()


def _age_identity(rng: random.Random, _context: Context) -> str:
    """The secret key of the age tool: the Bech32 of 32 bytes under 'age-secret-key-', written in capitals."""
    return _bech32("age-secret-key-", rng.randbytes(32)).upper()


def _encoded_pem(rng: random.Random, _context: Context) -> str:
    """The Base64 of a whole PEM file, as a Kubernetes manifest holds it."""
    label, key = rng.choice(PEM_KEYS)
    return _b64(f"{_pem(label, key(rng))}\n".encode())


def _ssh_string(data: bytes) -> bytes:
    return len(data).to_bytes(4, "big") + data


def _openssh_key(rng: random.Random, _context: Context) -> str:
    """An OpenSSH key file: the real frame of an unencrypted key (magic, cipher 'none', one key), then random bytes."""
    algorithm, public_size, private_size = rng.choice(((b"ssh-ed25519", 32, 160), (b"ssh-ed25519", 32, 176), (b"ssh-rsa", 270, 1200)))
    public = _ssh_string(algorithm) + _ssh_string(rng.randbytes(public_size))
    blob = b"openssh-key-v1\x00" + _ssh_string(b"none") * 2 + _ssh_string(b"") + (1).to_bytes(4, "big") + _ssh_string(public)
    return _pem("OPENSSH PRIVATE KEY", blob + _ssh_string(rng.randbytes(private_size)), width=70)


def _crc24(data: bytes) -> int:
    """The CRC-24 of OpenPGP armor (RFC 4880, section 6.1)."""
    crc = 0xB704CE
    for byte in data:
        crc ^= byte << 16
        for _ in range(8):
            crc <<= 1
            if crc & 0x1000000:
                crc ^= 0x1864CFB
    return crc & 0xFFFFFF


def _pgp_key(rng: random.Random, context: Context) -> str:
    """A PGP private key block: a secret-key packet header with a creation time before the document, random bytes, the CRC line."""
    created = datetime.datetime.combine(context.today, datetime.time(), datetime.UTC) - datetime.timedelta(days=rng.randint(30, 3000))
    data = bytes.fromhex("945804") + int(created.timestamp()).to_bytes(4, "big") + b"\x16" + rng.randbytes(rng.randint(360, 520))
    headers = rng.choice(([], [], ["Version: GnuPG v2"]))
    body = in_groups(_b64(data), 64, "\n").split("\n")
    return _armor("PGP PRIVATE KEY BLOCK", [*headers, "", *body, f"={_b64(_crc24(data).to_bytes(3, 'big'))}"])


def _wif_key(rng: random.Random, _context: Context) -> str:
    """Wallet import format of a compressed key: version byte 0x80, 32 bytes, 0x01. It has 52 characters and starts K or L."""
    return base58check(b"\x80" + rng.randbytes(32) + b"\x01")


def _ethereum_key(rng: random.Random, _context: Context) -> str:
    return f"{rng.choice(('0x', '0x', ''))}{rng.randbytes(32).hex()}"


def _bip39(entropy: bytes) -> str:
    """The BIP-39 phrase of 128 bits of entropy: 12 words of 11 bits, the last 4 bits are the start of the SHA-256."""
    bits = int.from_bytes(entropy, "big") << 4 | hashlib.sha256(entropy).digest()[0] >> 4
    return " ".join(BIP39_WORDS[bits >> 11 * (11 - index) & 0x7FF] for index in range(12))


def _seed_phrase(rng: random.Random, _context: Context) -> str:
    """A valid phrase. Entropy zero is the public test vector ('abandon ... about'), which is never labelled."""
    return _bip39(rng.randrange(1, 2 ** 128).to_bytes(16, "big"))


def _wireguard_key(rng: random.Random, _context: Context) -> str:
    """32 bytes clamped as a Curve25519 private key, in Base64 (44 characters)."""
    key = bytearray(rng.randbytes(32))
    key[0] &= 248
    key[31] = key[31] & 127 | 64
    return _b64(bytes(key))


# ---------- host names ----------


def _split_name(*split: tuple[str, str]) -> Shown:
    """A device name of several pieces, each with its entity type."""
    return Shown("".join(piece for piece, _ in split), split=split)


def _owned_device(models: tuple[str, ...], suffixes: tuple[str, ...]) -> Builder:
    """A builder of a device named after its owner, in the word order of the language: 'Maries-MacBook-Pro', 'MacBook-Pro-de-Marie'.
    The name as written is a PERSON_NAME piece, the rest is the HOSTNAME piece."""

    def build(rng: random.Random, context: Context) -> Shown:
        given, model, suffix = "-".join(_ascii_words(context.person.given)), rng.choice(models), rng.choice(suffixes)
        case = str.lower if rng.random() < 0.15 else str
        if context.lang == "en":
            return _split_name((case(f"{given}s"), "person_given_name"), (case(f"-{model}") + suffix, "hostname_personal_device"))
        ending = [(suffix, "hostname_personal_device")] if suffix else []
        return _split_name((case(f"{model}-{OWNER_WORDS[context.lang]}-"), "hostname_personal_device"), (case(given), "person_given_name"), *ending)

    return build


def _login_computer(rng: random.Random, context: Context) -> Shown:
    """A NetBIOS name with a login of the owner, 15 characters at most: the prefix is the HOSTNAME piece, the login is a USERNAME piece."""
    prefix = f"{rng.choice(MACHINE_PREFIXES)}-"
    login = _from_name(rng, context, ("{i}{f}", "{f}{i}", "{g}"))[:15 - len(prefix)]
    case = str.lower if rng.random() < 0.2 else str.upper
    return _split_name((case(prefix), "hostname_personal_device"), (case(login), "login_name"))


def _machine(rng: random.Random, context: Context) -> str:
    """The name of a server: role, stage and number in one of the usual orders. The role is one of the usual roles, or in half of the names
    a role of the systems of the domain of the document (DOMAIN_SERVER_ROLES)."""
    own_roles = DOMAIN_SERVER_ROLES.get(context.domain)
    role = rng.choice(own_roles if own_roles and rng.random() < 0.5 else SERVER_ROLES)
    naming = _site(rng, context, "server naming")  # one pattern and one stage for the servers of a document
    pattern, stage = naming.choice(MACHINE_PATTERNS), naming.choice(SERVER_STAGES)
    return pattern.format(role=role, stage=stage, number=rng.randint(1, 24))


def _server_fqdn(rng: random.Random, context: Context) -> str:
    return f"{_machine(rng, context)}.{_site(rng, context, 'internal label').choice(INTERNAL_LABELS)}.{_company_domain(rng, context)}"


def _windows_server(rng: random.Random, context: Context) -> str:
    directory = _site(rng, context, "directory domain")
    return f"{_machine(rng, context)}.{directory.choice(DIRECTORY_LABELS)}.{directory.choice(LOCAL_SUFFIXES)}"


CLOUD_SUBNETS = (_private_ipv4("10.0.0.0/16"), _private_ipv4("172.31.0.0/16"))


def _cloud_private_host(rng: random.Random, context: Context) -> str:
    address = rng.choice(CLOUD_SUBNETS)(rng, context)
    return f"ip-{address.replace('.', '-')}.{rng.choice(CLOUD_REGIONS)}.compute.internal"


def _cloud_public_host(rng: random.Random, context: Context) -> str:
    return f"ec2-{_public_ipv4(rng, context).replace('.', '-')}.{rng.choice(CLOUD_REGIONS)}.compute.amazonaws.com"


# ---------- signing secrets and recovery keys ----------


def _bitlocker_key(rng: random.Random, _context: Context) -> str:
    """48 digits in 8 groups of 6. Each group is 11 times a 16-bit number."""
    return "-".join(f"{rng.randrange(65536) * 11:06d}" for _group in range(8))


def _ethereum_form(rng: random.Random, context: Context) -> Shown:
    cue, syntax = rng.choice((("PRIVATE_KEY", "PRIVATE_KEY={value}"), ("ETH_PRIVATE_KEY", "ETH_PRIVATE_KEY={value}"), ("private_key", 'private_key: "{value}"')))
    return Shown(_ethereum_key(rng, context), syntax, cue)


# ---------- codes ----------

PWD_FORMS = ("?pwd={}", "&pwd={}", "pwd={}")
# carrier key -> language -> (field labels, phrases that fit inside a sentence; '{}' is the code). The phrase in front of the code is its cue.
CARRIERS: dict[str, dict[str, tuple[tuple[str, ...], tuple[str, ...]]]] = {
    "pin": {
        "en": (("PIN", "PIN code", "Card PIN"), ("the PIN {}", "the PIN code {}", "your PIN is {}")),
        "fr": (("Code PIN", "PIN", "Code secret"), ("le code PIN {}", "le code secret {}", "votre code PIN est le {}")),
        "es": (("PIN", "Código PIN", "Clave"), ("el PIN {}", "el código PIN {}", "la clave {}", "tu PIN es {}")),
        "de": (("PIN", "PIN-Code", "Geheimzahl"), ("die PIN {}", "der PIN-Code {}", "die Geheimzahl {}", "Ihre PIN lautet {}")),
        "it": (("PIN", "Codice PIN", "Codice segreto"), ("il PIN {}", "il codice PIN {}", "il codice segreto {}", "il tuo PIN è {}")),
        "pt": (("PIN", "Código PIN", "Senha do cartão"), ("o PIN {}", "o código PIN {}", "a senha do cartão {}", "o seu PIN é {}")),
    },
    "nip": {
        "fr": (("NIP", "Code NIP", "Votre NIP"), ("le NIP {}", "votre NIP est le {}", "NIP {}")),
        "es": (("NIP", "NIP de la tarjeta", "Tu NIP"), ("el NIP {}", "tu NIP es {}", "NIP {}")),
    },
    "otp": {
        "en": (("Verification code", "OTP", "One-time code", "2FA code"),
               ("the verification code {}", "the one-time code {}", "your OTP is {}", "the 2FA code {}")),
        "fr": (("Code de vérification", "Code à usage unique", "Code de validation"),
               ("le code de vérification {}", "le code à usage unique {}", "votre code de validation est le {}")),
        "es": (("Código de verificación", "Código de un solo uso", "OTP"),
               ("el código de verificación {}", "el código de un solo uso {}", "tu código de verificación es {}")),
        "de": (("Bestätigungscode", "Einmalcode", "SMS-Code"),
               ("der Bestätigungscode {}", "der Einmalcode {}", "Ihr Bestätigungscode lautet {}")),
        "it": (("Codice di verifica", "Codice monouso", "OTP"),
               ("il codice di verifica {}", "il codice monouso {}", "il tuo codice di verifica è {}")),
        "pt": (("Código de verificação", "Código de uso único", "OTP"),
               ("o código de verificação {}", "o código de uso único {}", "o seu código de verificação é {}")),
    },
    "tan": {"de": (("TAN", "pushTAN", "smsTAN"), ("die TAN {}", "TAN {}", "Ihre TAN lautet {}"))},
    "door": {
        "en": (("Door code", "Gate code", "Alarm code", "Key safe"),
               ("the door code {}", "the gate code {}", "the alarm code {}", "the key safe code {}")),
        "fr": (("Digicode", "Code porte", "Code portail", "Code alarme"),
               ("le digicode {}", "le code de la porte {}", "le code du portail {}", "le code de l'alarme {}")),
        "es": (("Código del portal", "Código de la puerta", "Clave de la alarma"),
               ("el código del portal {}", "el código de la puerta {}", "la clave de la alarma {}")),
        "de": (("Türcode", "Haustürcode", "Alarmcode", "Torcode"),
               ("der Türcode {}", "der Haustürcode {}", "der Alarmcode {}", "der Code für das Tor {}")),
        "it": (("Codice portone", "Codice cancello", "Codice allarme"),
               ("il codice del portone {}", "il codice del cancello {}", "il codice dell'allarme {}")),
        "pt": (("Código da porta", "Código do portão", "Código do alarme"),
               ("o código da porta {}", "o código do portão {}", "o código do alarme {}")),
    },
    "lock": {
        "en": (("Lock combination", "Locker code", "Padlock"), ("the lock combination {}", "the locker code {}", "the padlock combination {}")),
        "fr": (("Combinaison du cadenas", "Code du casier", "Cadenas"),
               ("la combinaison du cadenas {}", "le code du casier {}", "la combinaison {}")),
        "es": (("Combinación del candado", "Código de la taquilla", "Candado"),
               ("la combinación del candado {}", "el código de la taquilla {}", "la combinación {}")),
        "de": (("Zahlenkombination", "Spindcode", "Schlosscode"), ("die Zahlenkombination {}", "der Spindcode {}", "der Code für das Schloss {}")),
        "it": (("Combinazione del lucchetto", "Codice armadietto", "Lucchetto"),
               ("la combinazione del lucchetto {}", "il codice dell'armadietto {}", "la combinazione {}")),
        "pt": (("Combinação do cadeado", "Código do cacifo", "Cadeado"),
               ("a combinação do cadeado {}", "o código do cacifo {}", "a combinação {}")),
    },
    "meeting": {
        "en": (("Passcode", "Meeting passcode", "Access code"), ("the passcode {}", "the meeting passcode {}", "the access code {}")),
        "fr": (("Code secret", "Code d'accès", "Code de la réunion"), ("le code secret {}", "le code d'accès {}", "le code de la réunion {}")),
        "es": (("Código de acceso", "Código de la reunión", "Clave de acceso"),
               ("el código de acceso {}", "el código de la reunión {}", "la clave de acceso {}")),
        "de": (("Kenncode", "Meeting-Kenncode", "Zugangscode"), ("der Kenncode {}", "der Meeting-Kenncode {}", "der Zugangscode {}")),
        "it": (("Passcode", "Codice di accesso", "Codice della riunione"),
               ("il passcode {}", "il codice di accesso {}", "il codice della riunione {}")),
        "pt": (("Senha", "Código de acesso", "Senha da reunião"), ("a senha {}", "o código de acesso {}", "a senha da reunião {}")),
    },
    "dial_in": {
        "en": (("Dial-in PIN", "Conference PIN", "PIN"), ("the dial-in PIN {}", "the conference PIN {}", "then enter the PIN {}")),
        "fr": (("Code PIN téléphonique", "PIN de la conférence", "PIN"),
               ("le code PIN téléphonique {}", "le PIN de la conférence {}", "puis composez le PIN {}")),
        "es": (("PIN de acceso telefónico", "PIN de la conferencia", "PIN"),
               ("el PIN de acceso telefónico {}", "el PIN de la conferencia {}", "luego marque el PIN {}")),
        "de": (("Einwahl-PIN", "Konferenz-PIN", "PIN"), ("die Einwahl-PIN {}", "die Konferenz-PIN {}", "dann die PIN {}")),
        "it": (("PIN di accesso telefonico", "PIN della conferenza", "PIN"),
               ("il PIN di accesso telefonico {}", "il PIN della conferenza {}", "poi digita il PIN {}")),
        "pt": (("PIN de acesso telefónico", "PIN da conferência", "PIN"),
               ("o PIN de acesso telefónico {}", "o PIN da conferência {}", "depois digite o PIN {}")),
    },
    "booking": {
        "en": (("Booking PIN", "Reservation PIN", "PIN"), ("the booking PIN {}", "the reservation PIN {}", "the PIN {} of the booking")),
        "fr": (("Code PIN de la réservation", "PIN réservation", "Code secret"),
               ("le code PIN de la réservation {}", "le code secret {} de la réservation", "le PIN de réservation {}")),
        "es": (("PIN de la reserva", "Código PIN de reserva", "PIN"),
               ("el PIN de la reserva {}", "el código PIN {} de la reserva", "el PIN de reserva {}")),
        "de": (("Buchungs-PIN", "PIN der Buchung", "PIN"), ("die Buchungs-PIN {}", "die PIN {} der Buchung", "die PIN zur Buchung {}")),
        "it": (("PIN della prenotazione", "Codice PIN prenotazione", "PIN"),
               ("il PIN della prenotazione {}", "il codice PIN {} della prenotazione", "il PIN di prenotazione {}")),
        "pt": (("PIN da reserva", "Código PIN da reserva", "PIN"), ("o PIN da reserva {}", "o código PIN {} da reserva", "o PIN de reserva {}")),
    },
    "can": {"de": (("CAN", "Zugangsnummer (CAN)", "Kartenzugangsnummer"), ("die CAN {}", "die Zugangsnummer {}", "CAN {}", "die Kartenzugangsnummer (CAN) {}"))},
    "transport_pin": {"de": (("Transport-PIN", "Transport-PIN des Ausweises", "5-stellige Transport-PIN"),
                             ("die Transport-PIN {}", "Transport-PIN {}", "Ihre Transport-PIN lautet {}"))},
    "cie_pin": {"it": (("PIN CIE", "PIN della CIE", "Codice PIN CIE"), ("il PIN CIE {}", "il PIN della CIE {}", "PIN CIE {}"))},
    "dnie_pin": {"es": (("PIN del DNIe", "Clave del DNIe", "PIN del DNI electrónico"), ("el PIN del DNIe {}", "la clave del DNIe {}", "PIN del DNIe {}"))},
    "cc_pin": {"pt": (("PIN de autenticação", "PIN de autenticação do Cartão de Cidadão", "Código PIN de autenticação"),
                      ("o PIN de autenticação {}", "PIN de autenticação {}", "o código PIN de autenticação {}"))},
    # an access code of 8 to 12 digits (decision D40 N3): only the code word shows that the digits are a code
    "long_code": {
        "en": (("Access code", "Security code", "Code", "Second code"),
               ("the access code {}", "the security code {}", "the code {}", "the second code {}", "your access code is {}")),
        "fr": (("Code d'accès", "Code de sécurité", "Code", "Second code"),
               ("le code d'accès {}", "le code de sécurité {}", "le code {}", "le second code {}", "votre code d'accès est le {}")),
        "es": (("Código de acceso", "Código de seguridad", "Código", "Segundo código"),
               ("el código de acceso {}", "el código de seguridad {}", "el código {}", "el segundo código {}", "tu código de acceso es {}")),
        "de": (("Zugangscode", "Sicherheitscode", "Code", "Zweiter Code"),
               ("der Zugangscode {}", "der Sicherheitscode {}", "der Code {}", "der zweite Code {}", "Ihr Zugangscode lautet {}")),
        "it": (("Codice di accesso", "Codice di sicurezza", "Codice", "Secondo codice"),
               ("il codice di accesso {}", "il codice di sicurezza {}", "il codice {}", "il secondo codice {}", "il tuo codice di accesso è {}")),
        "pt": (("Código de acesso", "Código de segurança", "Código", "Segundo código"),
               ("o código de acesso {}", "o código de segurança {}", "o código {}", "o segundo código {}", "o seu código de acesso é {}")),
    },
    "pairing": {
        "en": (("Pairing code", "Passkey", "Setup code"), ("the pairing code {}", "the passkey {}", "enter the code {} on the device")),
        "fr": (("Code d'appairage", "Code de jumelage", "Code de configuration"),
               ("le code d'appairage {}", "le code de jumelage {}", "saisissez le code {} sur l'appareil")),
        "es": (("Código de emparejamiento", "Código de vinculación", "Código de configuración"),
               ("el código de emparejamiento {}", "el código de vinculación {}", "introduce el código {} en el dispositivo")),
        "de": (("Kopplungscode", "Pairing-Code", "Einrichtungscode"), ("der Kopplungscode {}", "der Pairing-Code {}", "geben Sie den Code {} am Gerät ein")),
        "it": (("Codice di abbinamento", "Codice di associazione", "Codice di configurazione"),
               ("il codice di abbinamento {}", "il codice di associazione {}", "inserisci il codice {} sul dispositivo")),
        "pt": (("Código de emparelhamento", "Código de pareamento", "Código de configuração"),
               ("o código de emparelhamento {}", "o código de pareamento {}", "introduza o código {} no dispositivo")),
    },
    "erezept": {"de": (("AccessCode", "Zugriffscode", "E-Rezept-Zugangscode"),
                       ("der AccessCode {}", "der Zugriffscode {}", "der Zugangscode des E-Rezepts {}")),
                "it": (("PIN-NRBE", "PIN della ricetta", "PIN ricetta bianca"), ("il PIN-NRBE {}", "il PIN della ricetta {}", "PIN-NRBE {}"))},
    "totp_setup": {
        "en": (("Setup key", "Secret key", "Authenticator key"), ("the setup key {}", "the secret key {}", "enter the key {} in the authenticator app")),
        "fr": (("Clé de configuration", "Clé secrète", "Clé d'authentification"),
               ("la clé de configuration {}", "la clé secrète {}", "saisissez la clé {} dans l'application d'authentification")),
        "es": (("Clave de configuración", "Clave secreta", "Clave del autenticador"),
               ("la clave de configuración {}", "la clave secreta {}", "introduce la clave {} en la aplicación de autenticación")),
        "de": (("Einrichtungsschlüssel", "Geheimer Schlüssel", "Authenticator-Schlüssel"),
               ("der Einrichtungsschlüssel {}", "der geheime Schlüssel {}", "geben Sie den Schlüssel {} in der Authenticator-App ein")),
        "it": (("Chiave di configurazione", "Chiave segreta", "Chiave dell'autenticatore"),
               ("la chiave di configurazione {}", "la chiave segreta {}", "inserisci la chiave {} nell'app di autenticazione")),
        "pt": (("Chave de configuração", "Chave secreta", "Chave do autenticador"),
               ("a chave de configuração {}", "a chave secreta {}", "introduza a chave {} na aplicação de autenticação")),
    },
    # The pwd parameter stands in a join link: the same in every language.
    "pwd": dict.fromkeys(LANGUAGES, (("pwd",), PWD_FORMS)),
}


def _digicode(rng: random.Random, _context: Context) -> str:
    """The code of a French door keypad: four digits and one of the letters A or B."""
    code, position = random_digits(rng, 4), rng.randrange(5)
    return f"{code[:position]}{rng.choice('AB')}{code[position:]}"


def _lock_combination(rng: random.Random, _context: Context) -> str:
    """The three numbers of a dial lock, each below 40. The first two are above 12: no order of day, month and year reads the
    combination as a date (measured before: 391 of 872 combinations read as a date, such as 24-08-13)."""
    return f"{rng.randint(13, 39):02d}-{rng.randint(13, 39):02d}-{rng.randrange(40):02d}"


def _spaced_code(rng: random.Random, _context: Context) -> str:
    size, length = rng.choice(((3, 6), (3, 6), (4, 8)))
    return in_groups(random_digits(rng, length), size, " ")


def _prefixed_code(rng: random.Random, _context: Context) -> str:
    prefix, length = rng.choice((("G", 6), ("G", 6), ("FB", 5)))
    return f"{prefix}-{random_digits(rng, length)}"


def _meeting_passcode(rng: random.Random, _context: Context) -> str:
    alphabet, length = rng.choice(((DIGITS, 6), (DIGITS, 6), (ALNUM, 6), (ALNUM, 8), (ALNUM, 10)))
    return token(rng, alphabet, length)


def _link_passcode(rng: random.Random, _context: Context) -> str:
    """The pwd parameter of a meeting link: the Base64 of a Base64 string, so it ends '09'."""
    return _b64(base64.b64encode(rng.randbytes(16)))


def _spoken(key: str, build: Callable[[random.Random, Context], str]) -> Builder:
    """A builder of a code inside a phrase of the language of the document (CARRIERS). The cue is the phrase in front of the code."""

    def shown(rng: random.Random, context: Context) -> Shown:
        labels, phrases = CARRIERS[key][context.lang]
        phrase = rng.choice(phrases)
        return Shown(build(rng, context), phrase.replace("{}", "{value}"), phrase.partition("{}")[0].strip(), labels=labels)

    return shown


# ---------- the formats ----------

# entity type -> description of a taxonomy format -> builder of the value
FORMATS: dict[str, dict[str, Builder]] = {
    "login_name": {
        "initial + surname": _name_login,
        "dotted": _name_login,
        "numbered": _held("numbered login", _numbered_login),
        "in a shell prompt": _shell_prompt,
        "ssh target": _ssh_target,
        "GB Government Gateway user ID, up to 12 characters, usually 12 digits": _held("government gateway", _shaped((NONZERO, (1,)), (DIGITS, (11,)))),
    },
    "windows_or_directory_login": {
        "domain login": _held("directory", _domain_login),
        "UPN": _held("directory", lambda rng, context: f"{_login(context)}@{_directory_domain(rng, context)}"),
        "LDAP uid": _held("directory", _ldap_uid),
        "Kerberos": _held("directory", lambda rng, context: f"{_login(context)}@{_directory_domain(rng, context).upper()}"),
    },
    "home_directory_login": {system: _home_path(system) for system in HOME_PATHS},
    "social_handle": {
        "at-form": _held("at handle", _at_handle),
        "dotted": _held("dotted handle", lambda rng, context: f"@{_from_name(rng, context, ('{g}.{f}', '{g}.{s}', '{c}.{s}', '{i}.{f}', '{g}.{f}{y}'))}"),
        "forum": _held("forum handle", lambda rng, _: f"u/{_word_handle(rng, ('_', '-', ''))}"),
        "federated": _held("federated handle", lambda rng, context: f"@{_from_name(rng, context, ('{g}', '{g}{f}', '{i}{f}', '{g}_{f}'))}@{rng.choice(FEDIVERSE_HOSTS)}"),
        "with platform cue": _held(INSTAGRAM, _platform_handle),
    },
    "messaging_account_id": {
        "Matrix, @localpart:server, lower case": _held("matrix", _matrix_id),
        "Signal username, name + . + 2 or more digits": _held("signal", _signal_username),
    },
    "gaming_handle": {
        "BattleTag, name of 3-12 letters or digits (not a digit first) + # + number": _held("battle tag", _battle_tag),
        "console name": _held("console name", _console_name),
        "in-game name": _held("game name", _game_name),
    },
    "payment_handle": {
        "cash tag": _held("cash tag", lambda rng, context: f"${_from_name(rng, context, ('{g}{j}', '{g}{f}', '{G}{F}', '{G}{J}', '{g}{f}{y}'))}"),
        "Venmo": _held("venmo", lambda rng, context: f"@{_from_name(rng, context, ('{g}-{f}', '{g}{f}', '{g}-{f}-{y}', '{G}-{F}'))}"),
        "Revolut": _held("revolut", _revolut_tag),
    },
    "social_profile_url": {
        "LinkedIn": _held("linkedin", _linkedin), "GitHub": _held("github", _github), "Instagram": _held(INSTAGRAM, _instagram),
        "Facebook": _held("facebook", _facebook), "Xing (DE, AT, CH)": _held("xing", _xing),
    },
    "personal_page_url": {
        "personal domain": _held("personal domain", _personal_domain),
        "staff page": _held("staff page", _staff_page),
        "link hub": _held("link hub", _site_page(("https://linktr.ee/", "https://linktr.ee/", "linktr.ee/"), ("{g}{f}", "{c}{s}", "{g}.{f}", "{g}_{f}", "{g}{j}{y}"))),
        "payment page": _held("payment page", _site_page(("paypal.me/", "https://paypal.me/", "https://www.paypal.me/"), ("{g}{f}", "{g}{s}", "{i}{f}", "{g}{f}{y}"))),
        "booking page": _held("booking page", _site_page(("calendly.com/", "https://calendly.com/"), ("{i}-{f}", "{g}-{f}", "{g}{f}", "{g}.{f}"))),
    },
    "url_with_person_identifier": {"user path": _held("user path", _user_path), "record path": _held("record path", _record_path), "query": _held("user query", _user_query)},
    "ipv4_public": {
        "plain": _public_ipv4,
        "with port": lambda rng, context: Shown(_public_ipv4(rng, context), f"{{value}}:{rng.choice(PORTS)}"),
        "in a mail header": _within(_public_ipv4, ("Received", "Received: from [{value}]"), ("Received", "Received: from unknown ([{value}])"),
                                    ("X-Originating-IP", "X-Originating-IP: [{value}]")),
        "in an indicator list": _public_ipv4,
    },
    "ipv4_private": {
        "10/8": LAN_ADDRESS,
        "192.168/16": _private_ipv4("192.168.0.0/16"),
        "CIDR": _private_cidr,
        "CGNAT": _private_ipv4("100.64.0.0/10"),
    },
    "ipv6_address": {
        "full": _full_ipv6,
        "compressed, documentation range": _documentation_ipv6,
        "with port": _ipv6_with_port,
        "link-local with zone": _link_local_ipv6,
    },
    "mac_address": {
        "colons": _mac(":", upper_share=0.3),
        "hyphens": _mac("-", upper_share=0.8),
        "Cisco form": _cisco_mac,
        "randomised (locally administered)": _mac(":", upper_share=0.3, local=True),
    },
    "imei": {
        "15 digits": _imei,
        "grouped": _grouped_imei,
        "IMEISV, 16 digits, no check digit": lambda rng, _: _imei_body(rng) + random_digits(rng, 2),
        "MEID of a CDMA phone (US, CA), 14 hex, the first 2 are A0 or higher": _meid,
    },
    "imsi": {f"{country} (MCC {country_code})": _imsi(country) for country, (country_code, _, _) in NETWORKS.items()},
    "iccid": {f"{country}, {ICCID_LENGTHS.get(country, 19)} digits": _iccid(country) for country in NETWORKS},
    "esim_eid": {"32 digits, the last 2 are check digits (legacy EIDs start 89 + 3-digit country code)": _eid},
    "asset_tag": {
        "with prefix": _prefixed_asset_tag,
        "labelled": _within(_labelled_asset_tag, ("ASSET", "ASSET {value}"), ("Asset", "Asset {value}"), ("ASSET TAG", "ASSET TAG {value}"),
                            ("Asset no.", "Asset no. {value}")),
        "de": _within(_dated_asset_tag, ("Inventarnummer", "Inventarnummer {value}"), ("Inventar-Nr.", "Inventar-Nr. {value}"), ("Inv.-Nr.", "Inv.-Nr. {value}")),
    },
    "os_device_id": {"Android ID, 16 hex": _android_id, "machine-id, 32 lower-case hex": _shaped((HEX, (32,)))},
    "advertising_id": {
        "Android (lower case UUID)": lambda rng, _: uuid4(rng),
        "Apple IDFA (upper case UUID)": lambda rng, _: uuid4(rng).upper(),
    },
    "push_notification_token": {
        "APNs device token, usually 64 hex (the length can change)": _shaped((HEX, (64,))),
        "Expo": _shaped("ExponentPushToken[", (ALNUM, (22,)), "]"),
    },
    "cookie_or_tracking_id": {
        "Google Analytics, GA1 + domain depth + random number + Unix time in seconds": _within(
            _analytics_cookie, ("_ga", "_ga={value}"), ("_ga", "Cookie: _ga={value}"), ("_ga", "_ga={value}; Path=/")),
        "Meta, fb + subdomain index + creation time in ms + random number": _within(
            _meta_cookie, ("_fbp", "_fbp={value}"), ("_fbp", "Cookie: _fbp={value}"), ("_fbp", "_fbp={value}; Path=/")),
        "anonymous id of Segment, a UUID": _within(
            lambda rng, _: uuid4(rng), ("ajs_anonymous_id", "ajs_anonymous_id={value}"), ("anonymousId", '"anonymousId": "{value}"')),
    },
    "browser_fingerprint": {"visitor id, 20 characters": _shaped((ALNUM, (20,))), "32 hex": _shaped((HEX, (32,)))},
    "password_human_chosen": {
        "word + digits + symbol": _chosen_password,
        "German": _german_password,
        "leetspeak": _leet_password,
        "keyboard walk": _keyboard_walk,
    },
    "password_generated": {"16 random printable characters": _shaped((ALNUM + SYMBOLS, (16,))), "grouped": _grouped_password},
    "passphrase": {"words with a separator": _passphrase("--._"), "with spaces": _passphrase(" ")},
    "password_temporary": {"en": _welcome_password, "fr": _welcome_password, "de": _welcome_password, "numbered": _numbered_password},
    "wifi_key": {"router default": _router_key, "home-made": _home_wifi_key, "QR payload (only the P part)": _wifi_qr},
    "connection_string_password": {"URI": _uri_connection, "ADO.NET": _ado_connection, "JDBC": _jdbc_connection},
    "inline_command_password": {"curl": _curl_password, "glued to -p": _glued_password, "URL": _url_password, ".netrc": _netrc_password},
    "network_shared_secret": {
        "SNMP": _within(_shaped((ALNUM, (8, 10, 12, 16))), ("community", "snmp-server community {value} RO"), ("community", "snmp-server community {value} RW"),
                        ("rocommunity", "rocommunity {value}")),
        "RADIUS": _within(lambda rng, _: _random_password(rng, "!#%*+-_", 12, 24), ("secret", "secret = {value}"), ("secret", "secret {value}"),
                          ("key", "radius-server key {value}")),
        "Cisco type 7": _within(_cisco_secret, ("password 7", "password 7 {value}"), ("enable password 7", "enable password 7 {value}"),
                                ("password 7", "username admin password 7 {value}")),
    },
    "pin_numeric": {
        "4 digits": _spoken("pin", lambda rng, _: _code(rng, 4)),
        "6 digits": _spoken("pin", lambda rng, _: _code(rng, 6)),
        "QC and MX word": _spoken("nip", lambda rng, _: _code(rng, 4)),
    },
    "one_time_code": {
        "6 digits": _spoken("otp", lambda rng, _: random_digits(rng, 6)),
        "spaced": _spoken("otp", _spaced_code),
        "with prefix": _spoken("otp", _prefixed_code),
        "German banking": _spoken("tan", lambda rng, _: random_digits(rng, 6)),
    },
    "backup_recovery_codes": {"Google backup code, 8 digits in two groups": lambda rng, _: f"{random_digits(rng, 4)} {random_digits(rng, 4)}"},
    "physical_access_code": {
        "digits": _spoken("door", lambda rng, _: _code(rng, rng.choice((4, 4, 5, 6)))),
        "French digicode": _spoken("door", _digicode),
        "with hash keys": _spoken("door", lambda rng, _: rng.choice(("#{}#", "{}#", "*{}#", "#{}")).format(_code(rng, 4))),
        "lock combination": _spoken("lock", _lock_combination),
    },
    "meeting_passcode": {
        "passcode": _spoken("meeting", _meeting_passcode),
        "pwd parameter of a join link": _spoken("pwd", _link_passcode),
        "dial-in PIN": _spoken("dial_in", lambda rng, _: f"{random_digits(rng, rng.choice((4, 6, 6, 8)))}#"),
        "booking PIN, 4 digits": _spoken("booking", lambda rng, _: _code(rng, 4)),
    },
    "sim_or_porting_code": {
        "PUK, 8 digits": lambda rng, _: random_digits(rng, 8),
        "eSIM activation code, LPA:1$ + SM-DP+ address + $ + matching ID": _activation_code,
        "FR RIO of a mobile line, 12 characters = operator 2 + E or P + contract 6 + key 3 (the example goes with the number 06 39 98 12 34)": _rio,
    },
    "prepaid_voucher_pin": {
        "16 digits in 4 groups": lambda rng, _: in_groups(random_digits(rng, 16), 4, rng.choice((" ", " ", "-"))),
        "gift card code": _gift_card_code,
    },
    "eid_card_access_number": {
        "DE card access number (CAN), 6 digits": _spoken("can", lambda rng, _: _code(rng, 6)),
        "DE transport PIN, 5 digits": _spoken("transport_pin", lambda rng, _: _code(rng, 5)),
        "IT CIE PIN, 8 digits": _spoken("cie_pin", lambda rng, _: _code(rng, 8)),
        "ES DNIe PIN, 8 to 16 letters and digits": _spoken("dnie_pin", _shaped((ALNUM, tuple(range(8, 17))))),
        "PT Cartão de Cidadão PIN de autenticação, 4 digits": _spoken("cc_pin", lambda rng, _: _code(rng, 4)),
    },
    "generic_api_key": {
        "32 hex in a key field": _within(_shaped((HEX, (32,))), ("api_key", "api_key = {value}"), ("api_key", 'api_key: "{value}"'), ("apikey", "apikey={value}"),
                                         ("API_KEY", "API_KEY={value}"), ("client_secret", "client_secret = {value}"), ("auth_token", "auth_token={value}")),
        "40 letters and digits in a header": _within(_shaped((ALNUM, (40,))), ("X-API-Key", "X-API-Key: {value}"), ("x-api-key", "x-api-key: {value}"),
                                                     ("X-Api-Key", '-H "X-Api-Key: {value}"')),
    },
    "aws_access_key": {
        "key id, AKIA or ASIA + 16 characters from A-Z and 2-7": lambda rng, _: rng.choice(("AKIA", "AKIA", "ASIA")) + token(rng, BASE32, 16),
        "secret access key, 40 characters from A-Z a-z 0-9 / +": _shaped((ALNUM + "/+", (40,))),
    },
    "cloud_provider_key": {
        "Google API key, AIza + 35 characters": _shaped("AIza", (URL_SAFE, (35,))),
        "Azure storage account key, 88 Base64 characters": _within(lambda rng, _: _b64(rng.randbytes(64)), ("AccountKey", "AccountKey={value}"),
                                                                   ("AccountKey", "AccountKey={value};"), ("AZURE_STORAGE_KEY", "AZURE_STORAGE_KEY={value}")),
        "Azure AD client secret (3 characters + digit + Q~ + 31-34)": _shaped((ALNUM, (3,)), (DIGITS, (1,)), "Q~", (ALNUM + "_~.-", (31, 32, 33, 34))),
        "DigitalOcean": _shaped("dop_v1_", (HEX, (64,))),
    },
    "source_forge_token": {
        "GitHub classic token, ghp_ + 36 letters and digits": _github_token,
        "GitHub fine-grained": _shaped("github_pat_", (ALNUM, (22,)), "_", (ALNUM, (59,))),
        "GitLab": _shaped("glpat-", (URL_SAFE, (20,))),
        "Atlassian": _shaped("ATATT3xFfGF0", (URL_SAFE, (171,)), "=", (UPPER_HEX, (8,))),
    },
    "package_or_ci_token": {
        "npm": _shaped("npm_", (ALNUM, (36,))),
        "PyPI": _shaped("pypi-AgEIcHlwaS5vcmc", (URL_SAFE, (70, 85, 108, 136, 157))),
        "Docker Hub": _shaped("dckr_pat_", (URL_SAFE, (27,))),
        "Vault": _shaped("hvs.", (URL_SAFE, tuple(range(90, 121)))),
        "in .npmrc": _within(_shaped("npm_", (ALNUM, (36,))), ("_authToken", "//registry.npmjs.org/:_authToken={value}")),
    },
    "messaging_bot_token": {
        "Slack bot token": _shaped("xoxb-", (DIGITS, (10, 11, 12, 13)), "-", (DIGITS, (10, 11, 12, 13)), "-", (ALNUM, (24,))),
        "Telegram bot token, bot id + ':' + 35 characters": _shaped((NONZERO, (1,)), (DIGITS, (7, 8, 9)), ":AA", (URL_SAFE, (33,))),
        "Discord bot token": _discord_token,
    },
    # A test key has the prefix sk_test_ and the body of a live key (change S11: a test key in full format is labelled). The prefixes are
    # read in https://docs.stripe.com/keys on 2026-11-27 (its sample key has a body of 24 characters); the body of 99 characters is the second
    # length of the live key of this table and has no source (decision D43).
    "payment_provider_key": {
        "Stripe secret key": _shaped("sk_live_", (ALNUM, (24, 99))),
        "Stripe test key": _shaped("sk_test_", (ALNUM, (24, 99))),
        "Stripe webhook secret": _shaped("whsec_", (ALNUM, (32, 36, 40))),
        "Shopify": _shaped("shpat_", (HEX, (32,))),
        "Square": _shaped("sq0atp-", (URL_SAFE, (22,))),
    },
    "ai_provider_key": {
        "OpenAI project key": _shaped("sk-proj-", (URL_SAFE, (58, 74)), "T3BlbkFJ", (URL_SAFE, (58, 74))),
        "Anthropic": _shaped("sk-ant-api03-", (URL_SAFE, (93,)), "AA"),
        "Hugging Face": _shaped("hf_", (string.ascii_letters, (34,))),
        "Groq": _shaped("gsk_", (ALNUM, (52,))),
    },
    "saas_or_monitoring_token": {
        "SendGrid": _shaped("SG.", (URL_SAFE, (22,)), ".", (URL_SAFE, (43,))),
        "Twilio API key SID": _shaped("SK", (HEX, (32,))),
        "Sentry": _shaped("sntryu_", (HEX, (64,))),
        "Notion": _shaped("ntn_", (DIGITS, (11,)), (ALNUM, (35,))),
        "Datadog API key, 32 hex in a named field": _within(_shaped((HEX, (32,))), ("DD_API_KEY", "DD_API_KEY={value}"), ("DD_API_KEY", "DD_API_KEY: {value}"),
                                                            ("DATADOG_API_KEY", "DATADOG_API_KEY={value}")),
    },
    "app_signing_secret": {
        "Django SECRET_KEY, 50 characters of lower-case letters, digits and symbols": _within(
            _shaped((DJANGO_KEY, (50,))), ("SECRET_KEY", "SECRET_KEY = '{value}'"), ("SECRET_KEY", 'SECRET_KEY = "{value}"'),
            ("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY={value}")),
        "Laravel": _within(lambda rng, _: f"base64:{_b64(rng.randbytes(32))}", ("APP_KEY", "APP_KEY={value}")),
        "JWT secret": _within(_shaped((ALNUM, (20, 32, 43, 64))), ("JWT_SECRET", "JWT_SECRET={value}"), ("JWT_SECRET", 'JWT_SECRET="{value}"'),
                              ("jwt_secret", "jwt_secret: {value}")),
    },
    "jwt": {"three Base64url parts with dots": _jwt},
    "bearer_or_session_token": {
        "bearer header": _within(_shaped((ALNUM, (1,)), (URL_SAFE, tuple(range(26, 47))), (ALNUM, (1,))), ("Authorization: Bearer", "Authorization: Bearer {value}"),
                                 ("Authorization: Bearer", '-H "Authorization: Bearer {value}"'), ("access_token", '"access_token": "{value}"')),
        "session cookie": _within(_shaped((UPPER_HEX, (32,))), ("JSESSIONID", "JSESSIONID={value}"), ("JSESSIONID", "Cookie: JSESSIONID={value}"),
                                  ("JSESSIONID", "Set-Cookie: JSESSIONID={value}; Path=/; HttpOnly")),
        "PHP session": _within(_shaped((PHP_SESSION, (26, 32))), ("PHPSESSID", "PHPSESSID={value}"), ("PHPSESSID", "Cookie: PHPSESSID={value}"),
                               ("PHPSESSID", "Set-Cookie: PHPSESSID={value}; path=/")),
    },
    "secret_url_token": {"reset link": _reset_link, "signed URL": _signed_url, "Azure SAS": _azure_sas, "invite link": _invite_link},
    "webhook_url": {
        "Slack": _shaped("https://hooks.slack.com/services/T", (UPPER_ALNUM, (8, 10)), "/B", (UPPER_ALNUM, (8, 10)), "/", (ALNUM, (24,))),
        "Discord": _shaped("https://discord.com/api/webhooks/", (NONZERO, (1,)), (DIGITS, (17, 18)), "/", (URL_SAFE, (68,))),
        "Teams": _teams_webhook,
    },
    "software_licence_key": {
        "5 groups of 5": lambda rng, _: in_groups(token(rng, WINDOWS_KEY, 25), 5, "-"),
        "4 groups of 4": lambda rng, _: in_groups(token(rng, UPPER_ALNUM, 16), 4, "-"),
    },
    "pem_private_key": {
        "multi-line block": _pem_block,
        "one line with written \\n inside JSON (service-account file)": _within(_json_pem, ("private_key", '"private_key": "{value}"')),
    },
    "ssh_or_pgp_private_key": {"OpenSSH": _openssh_key, "PGP": _pgp_key},
    "wallet_private_key": {"Bitcoin WIF, 52 characters starting K or L": _wif_key, "Ethereum, 64 hex in a key field": _ethereum_form},
    "seed_phrase": {"12 lower-case words from the BIP-39 list, with spaces": _seed_phrase},
    "vpn_or_tunnel_key": {
        "WireGuard, 44 Base64 characters": _within(_wireguard_key, ("PrivateKey", "PrivateKey = {value}")),
        "age": _shaped("AGE-SECRET-KEY-1", (BECH32, (58,))),
    },
    "encoded_secret_material": {
        "Kubernetes Secret value": _within(_encoded_pem, ("tls.key", "tls.key: {value}")),
        "kubeconfig": _within(_encoded_pem, ("client-key-data", "client-key-data: {value}")),
    },
    "disk_recovery_key": {
        "BitLocker, 48 digits in 8 groups of 6": _bitlocker_key,
        "FileVault, 24 letters and digits, shown in 6 groups of 4": lambda rng, _: in_groups(token(rng, UPPER_ALNUM, 24), 4, "-"),
    },
    "url_public": {"with path": _page_url, "without scheme": _bare_url, "with query": _query_url},
    "domain_name": {"company domain": _company_domain, "internationalised": _idn_domain},
    "hostname_personal_device": {
        "with a name": _held("computer", _owned_device(LAPTOP_MODELS, (".local", ""))),
        "with a login": _held("computer", _login_computer),
        "Windows default": _held("computer", lambda rng, _: f"{rng.choice(('DESKTOP', 'DESKTOP', 'LAPTOP'))}-{token(rng, UPPER_ALNUM, 7)}"),
        "phone": _held("phone", _owned_device(PHONE_MODELS, ("",))),
    },
    "hostname_internal_server": {
        "FQDN": _server_fqdn,
        "Windows domain": _windows_server,
        "cloud": _cloud_private_host,
        "with an embedded public address (one HOSTNAME span)": _cloud_public_host,
        "bare machine name": _machine,
    },
    # ---- build round 5 (label space v2) ----
    "access_code_long": {
        "9 digits": _spoken("long_code", _long_code(9)),
        "9 digits with spaces": _spoken("long_code", _long_code(9, " ")),
        "9 digits with hyphens": _spoken("long_code", _long_code(9, "-")),
        "9 digits with dots": _spoken("long_code", _long_code(9, ".")),
        "8 digits": _spoken("long_code", _long_code(8)),
        "10 digits": _spoken("long_code", _long_code(10)),
        "12 digits": _spoken("long_code", _long_code(12)),
    },
    "device_pairing_or_setup_code": {
        "Bluetooth passkey, 6 digits": _spoken("pairing", lambda rng, _: random_digits(rng, 6)),
        "device login code, 8 capital letters in two groups": _spoken("pairing", lambda rng, _: f"{token(rng, DEVICE_CODE, 4)}-{token(rng, DEVICE_CODE, 4)}"),
    },
    # Italy: the PIN-NRBE of a ricetta bianca elettronica, "un identificativo della ricetta bianca elettronica di quattro cifre, univoco per
    # paziente nel corso dell'anno"; the pharmacy reads the prescription with it and the codice fiscale (Sistema Tessera Sanitaria, as cited
    # on https://www.certifico.com/news/ricetta-bianca-elettronica-ricetta-non-a-carico-ssn-note, read on 2026-11-27).
    "eprescription_access_code": {"DE E-Rezept access code, 64 hex": _spoken("erezept", _shaped((HEX, (64,)))),
                                  "IT PIN-NRBE of a ricetta bianca elettronica, 4 digits": _spoken("erezept", lambda rng, _: _code(rng, 4))},
    "basic_auth_encoded": {
        "basic auth header": _within(_basic_auth, ("Authorization: Basic", "Authorization: Basic {value}"), ("Authorization: Basic", '-H "Authorization: Basic {value}"')),
        "Docker config auth field": _within(_basic_auth, ("auth", '"auth": "{value}"')),
        "npm _auth": _within(_basic_auth, ("_auth", "_auth={value}"), ("_auth", "//registry.npmjs.org/:_auth={value}")),
    },
    "oauth_client_secret": {
        "40 hex in a secret field": _within(_shaped((HEX, (40,))), ("client_secret", "client_secret={value}"), ("CLIENT_SECRET", "CLIENT_SECRET={value}"),
                                            ("OAUTH_CLIENT_SECRET", "OAUTH_CLIENT_SECRET={value}")),
        "letters and digits in a secret field": _within(_shaped((ALNUM, (32, 40, 48))), ("client_secret", '"client_secret": "{value}"'),
                                                        ("clientSecret", 'clientSecret: "{value}"'), ("client_secret", "client_secret = {value}")),
    },
    "identity_provider_token": {
        "Okta API token, 00 + 40 characters, in an SSWS header": _within(
            _shaped("00", (URL_SAFE, (40,))), ("Authorization: SSWS", "Authorization: SSWS {value}"), ("Authorization: SSWS", '-H "Authorization: SSWS {value}"'),
            ("OKTA_API_TOKEN", "OKTA_API_TOKEN={value}")),
    },
    "secret_manager_token": {
        "Vault batch token": _shaped("hvb.", (URL_SAFE, tuple(range(138, 181)))),
        "Vault legacy service token, s. + 24 letters and digits, in a token field": _within(
            _shaped("s.", (ALNUM, (24,))), ("VAULT_TOKEN", "VAULT_TOKEN={value}"), ("X-Vault-Token", "X-Vault-Token: {value}"), ("VAULT_TOKEN", "export VAULT_TOKEN={value}")),
        "Doppler personal token": _shaped("dp.pt.", (ALNUM, (43,))),
        "1Password service account token": _shaped("ops_eyJ", (ALNUM + "+/", tuple(range(250, 301)))),
    },
    "totp_seed_or_otpauth_uri": {
        "otpauth URI (the span is the secret parameter)": _otpauth_uri,
        "setup key in groups of 4": _spoken("totp_setup", _setup_key),
        "Base32 in a secret field": _within(_totp_seed, ("TOTP_SECRET", "TOTP_SECRET={value}"), ("totp_secret", 'totp_secret: "{value}"'), ("OTP_SECRET", "OTP_SECRET={value}")),
    },
    "master_or_unseal_key": {
        "Vault unseal key, 44 Base64 characters": _within(
            lambda rng, _: _b64(rng.randbytes(rng.choice((32, 33)))), *((f"Unseal Key {number}", f"Unseal Key {number}: {{value}}") for number in range(1, 6))),
        "Rails master key, 32 hex": _within(_shaped((HEX, (32,))), ("RAILS_MASTER_KEY", "RAILS_MASTER_KEY={value}"), ("RAILS_MASTER_KEY", "export RAILS_MASTER_KEY={value}")),
    },
    "pem_private_key_escaped_one_line": {
        "in an environment variable": _within(_escaped_pem, ("PRIVATE_KEY", 'PRIVATE_KEY="{value}"'), ("JWT_PRIVATE_KEY", 'JWT_PRIVATE_KEY="{value}"'),
                                              ("GITHUB_APP_PRIVATE_KEY", 'GITHUB_APP_PRIVATE_KEY="{value}"')),
        "in a JSON or YAML string": _within(_escaped_pem, ("privateKey", '"privateKey": "{value}"'), ("private_key_pem", 'private_key_pem: "{value}"')),
    },
    "one_line_private_key_other_format": {
        "age identity in a key variable": _within(_age_identity, ("SOPS_AGE_KEY", "SOPS_AGE_KEY={value}"), ("AGE_SECRET_KEY", "AGE_SECRET_KEY={value}"),
                                                  ("SOPS_AGE_KEY", "export SOPS_AGE_KEY={value}")),
    },
    "medical_device_serial_or_udi": {"GS1 UDI with a serial part": _udi(production_date=False), "GS1 UDI with production date": _udi(production_date=True)},
}
# The share of a format that is rare in real documents, where the document allows it (_fits). The other formats are drawn evenly.
RARE_FORMATS = {("domain_name", "internationalised"): IDN_SHARE}
# (entity type, format) -> how many times the format stands in the draw of the formats that are not rare (1 when not listed). Six long
# access codes in ten have 9 digits (decision D40 N3): the four forms of 9 digits stand 9 times each, the three other lengths 8 times.
DRAW_COUNTS = {("access_code_long", description): 9 if description.startswith("9 digits") else 8 for description in FORMATS["access_code_long"]}
# entity type -> the entity types whose value on the sheet a format of this type reads (Context.values)
READS = {
    "basic_auth_encoded": ("login_name", "password_human_chosen"), "jwt": ("email_address_personal",), "sim_or_porting_code": ("phone_fr",),
    "wifi_key": ("wifi_ssid",), "social_profile_url": ("social_handle",),
}
# The types whose maker reads the organisation of the sheet: for its domain (_company_domain: the name of the organisation, else its e-mail
# address) or for the convention of its logins (_shared: the name).
for _entity_type_id in ("domain_name", "url_public", "personal_page_url", "url_with_person_identifier", "windows_or_directory_login", "messaging_account_id",
                        "hostname_internal_server", "connection_string_password", "inline_command_password", "secret_url_token", "webhook_url", "jwt",
                        "totp_seed_or_otpauth_uri"):
    READS[_entity_type_id] = READS.get(_entity_type_id, ()) + ORGANISATION_TYPES + MAILBOX_TYPES
for _entity_type_id in ("login_name", "home_directory_login", "basic_auth_encoded"):
    READS[_entity_type_id] = READS.get(_entity_type_id, ()) + ORGANISATION_TYPES
# entity type -> the youngest age of its holder (see the rule "Age" in the module text). A type that is not here has no age rule.
MIN_AGES: dict[str, int] = {
    **{entity_type_id: SCHOOL_AGE for entity_type_id in FORMATS if taxonomy.ENTITY[entity_type_id].label_class == "PASSWORD"},
    **dict.fromkeys(SCHOOL_TYPES, SCHOOL_AGE),
    **{entity_type_id: ONLINE_AGE for entity_type_id in FORMATS if taxonomy.ENTITY[entity_type_id].label_class in ONLINE_CLASSES},
    **dict.fromkeys(PLATFORM_TYPES, ONLINE_AGE),
}

# Field labels of the pool (common.field_labels) that name one format of their entity type.
# entity type -> start of the description of a format -> (pattern, label). The pattern holds the words that name the format in a label,
# written in lower case without accents; a word counts at its start, so 'anonym' also finds 'anonymous_id'. The label is a label that this
# module holds for the format ("" for none). Under the start "" stands the pattern of the labels that fit no format of this module:
# they name a format that is not made, or the whole string around the value.
FORMAT_NAMES: dict[str, dict[str, tuple[str, str]]] = {
    "login_name": {"GB Government Gateway": ("gateway", "Government Gateway user ID"), "": ("online banking|verfuger", "")},
    "windows_or_directory_login": {
        "domain login": (r"domain|domin|domane|samaccount|netbios", ""), "UPN": (r"principal|upn\b|prinzipal", ""), "LDAP uid": (r"uid\b|ldap", "uid"),
        "Kerberos": ("kerberos", "Kerberos principal"),
    },
    "home_directory_login": {"": ("^nom d'utilisateur|^identifiant|^nom du profil|^compte|username|home_user|^usuario|^nombre de usuario|^nome utente|^utente$", "")},
    "social_handle": {
        "at-form": (r"twitter|x\b|telegram|tiktok", ""), "dotted": ("insta", ""), "forum": ("reddit", "Reddit"), "federated": ("mastodon", "Mastodon"),
        "with platform cue": ("insta", ""), "": ("snap", ""),
    },
    "messaging_account_id": {
        "Matrix": ("matrix", "Matrix ID"), "Signal": ("signal", "Signal username"),
        "": ("discord|skype|slack|telegram|messenger|display|affichage|mostrar|anzeige|visualizzato|apresentar|exibicao", ""),
    },
    "gaming_handle": {"BattleTag": ("battle", "BattleTag"), "": ("psn|steam", "")},
    "payment_handle": {"cash tag": ("cash", "Cash App"), "Venmo": ("venmo", "Venmo"), "Revolut": ("revolut|revtag", "Revolut"), "": ("paypal|satispay", "")},
    "social_profile_url": {
        "LinkedIn": ("linkedin|professionnel", ""), "GitHub": ("github", ""), "Instagram": ("instagram", ""), "Facebook": ("facebook", ""), "Xing": ("xing", ""),
    },
    "personal_page_url": {
        "link hub": ("linktree|link-seite", "Linktree"), "payment page": ("paypal", "PayPal.Me"), "booking page": ("booking|calendly", "Calendly"),
        "": ("blog|portfolio", ""),
    },
    "ipv4_private": {"": ("dhcp", "")},
    "ipv6_address": {"link-local": ("link-local", ""), "": ("aaaa", "")},
    "imei": {
        "15 digits": (r"imei(?!sv)", ""), "grouped": (r"imei(?!sv)", ""), "IMEISV": ("imeisv", "IMEISV"), "MEID": ("meid", "MEID"), "": (r"esn\b", ""),
    },
    "os_device_id": {"Android ID": ("android", "android_id"), "machine-id": (r"machine(?!guid)|maschinen|maquina", "machine-id"), "": ("udid|hardware|machineguid", "")},
    "advertising_id": {"Android": ("gaid|aaid|google|adid", "GAID"), "Apple IDFA": ("idfa", "IDFA"), "": ("idfv", "")},
    "push_notification_token": {
        "APNs device token": ("apns|device|appareil|dispositivo|gerate", "APNs device token"), "Expo": ("expo", "ExponentPushToken"), "": ("fcm|registr", ""),
    },
    "cookie_or_tracking_id": {
        "Google Analytics": (r"_ga\b|analytics|client", "_ga"), "Meta": ("_fbp", "_fbp"), "anonymous id of Segment": ("anonym", "ajs_anonymous_id"),
        "": ("distinct|visit|besucher|browser|navegador", ""),
    },
    "connection_string_password": {"": ("connection ?string|chaine|cadena|database_url|mongo|redis", "")},
    "inline_command_password": {"": ("commande de connexion|fichier", "")},
    "network_shared_secret": {
        "SNMP": ("snmp|communaut|comunidad|community", "SNMP community"),
        "RADIUS": ("radius|shared[ _]secret|secret partage|secreto compartido|segreto condiviso|segredo partilhado|segredo compartilhado|gemeinsamer", "RADIUS secret"),
        "Cisco type 7": ("enable|key-string", "enable password"),
        "": (r"psk\b|pre-shared|pre_shared|preshared|precompartida|pre-partagee|precondivisa|pre-partilhada|pre-compartilhada|cle partagee|clave compartida|vorab", ""),
    },
    "pin_numeric": {"QC and MX word": (r"nip\b", "")},
    "one_time_code": {"German banking": (r"tan\b", "")},
    "physical_access_code": {
        "French digicode": ("digicode", ""),
        "lock combination": ("lock|combin|cadenas|candado|zahlenschloss|lucchetto|cadeado|casier|taquilla|casillero|schliessfach|spind|armadietto|cacifo", ""),
    },
    "meeting_passcode": {
        "passcode": ("passcode|password|passwort|kenncode|zugangscode|code d'acces|code secret|mot de passe|codigo de acceso|contrasena|clave|codice di accesso|"
                     "codigo de acesso|palavra-passe|senha da reuniao|access", ""),
        "pwd parameter": (r"pwd\b", ""),
        "dial-in PIN": ("dial|conference|participant|einwahl|teilnehmer|code pin de la reunion|pin de la reunion|pin riunione|pin da reuniao|pin de acesso", ""),
        "booking PIN": ("booking|prenotazione|reserva|reservation|buchung", ""),
    },
    "sim_or_porting_code": {
        "PUK": ("puk", "PUK"), "eSIM activation code": ("esim|activation_code", ""), "FR RIO": (r"rio\b|code_rio|releve", "RIO"),
        "": (r"port|transfer|pac\b|pac_|stac|migra|super-pin|rufnummern|nip de|trasferimento", ""),
    },
    "prepaid_voucher_pin": {
        "16 digits in 4 groups": ("recharge|recarga|top-up|auflade|ladecode|ricarica|carregamento|scratch|rubbel|guthaben|prepa", ""),
        "gift card code": ("gift|cadeau|regalo|geschenk|presente|oferta", ""),
    },
    "eid_card_access_number": {"DE card access number": (r"can\b|zugangsnummer|card access", ""), "DE transport PIN": ("transport", ""), "": ("puk|ausweis-pin", "")},
    "aws_access_key": {"key id": (r"id\b|credential", "AWS_ACCESS_KEY_ID"), "secret access key": ("secret|geheim|segreta", "AWS_SECRET_ACCESS_KEY")},
    "cloud_provider_key": {
        "Google API key": ("google", "GOOGLE_API_KEY"),
        "Azure storage account key": ("accountkey|account key|storage|stockage|almacenamiento|speicher|archiviazione|armazenamento", "AccountKey"),
        "Azure AD client secret": ("azure_client|client", "AZURE_CLIENT_SECRET"), "DigitalOcean": ("digitalocean", "DigitalOcean token"),
        "": ("sharedaccess|condivisa|clave de acceso de azure", ""),
    },
    "source_forge_token": {
        "GitHub classic": ("github|gh_", ""), "GitHub fine-grained": ("github|gh_", ""), "GitLab": ("gitlab|private-token", ""),
        "Atlassian": ("atlassian", "Atlassian API token"),
    },
    "package_or_ci_token": {
        "npm": ("npm|_authtoken", ""), "in .npmrc": ("npm|_authtoken", ""), "PyPI": ("pypi|twine", "PyPI token"), "Docker Hub": ("docker", "Docker Hub access token"),
        "Vault": ("vault", "VAULT_TOKEN"), "": (r"ci(\b|_)", ""),
    },
    "messaging_bot_token": {"Slack bot token": ("slack", ""), "Telegram bot token": ("telegram", ""), "Discord bot token": ("discord", "DISCORD_BOT_TOKEN")},
    "payment_provider_key": {
        # a label of the webhook secret names Stripe too, before or after the word webhook ('Secret du webhook Stripe'): it is no label of a key
        "Stripe secret key": (r"^(?!.*webhook).*stripe", ""), "Stripe test key": (r"^(?!.*webhook).*stripe", ""), "Stripe webhook secret": ("webhook", ""),
        "Shopify": ("shopify", "Shopify access token"),
        "Square": ("square", "Square access token"),
    },
    "ai_provider_key": {"OpenAI": ("openai", ""), "Anthropic": ("anthropic", ""), "Hugging Face": ("hugging|hf_", ""), "Groq": ("groq", "GROQ_API_KEY")},
    "saas_or_monitoring_token": {
        "SendGrid": ("sendgrid", "SENDGRID_API_KEY"), "Twilio": ("twilio", "TWILIO_API_KEY"), "Sentry": ("sentry", "SENTRY_AUTH_TOKEN"), "Notion": ("notion", "NOTION_TOKEN"),
        "Datadog": ("datadog|dd_", "DD_API_KEY"),
    },
    "app_signing_secret": {
        "Django": (r"secret_key\b|django", "SECRET_KEY"), "Laravel": ("app_key|app key", "APP_KEY"), "JWT secret": ("jwt", "JWT_SECRET"),
        "": ("totp|setup|configura|encrypt|signing|chiffrement|cifra|verschlusselung|encripta|firma|signature|signier|assinatura|secret_key_base", ""),
    },
    "bearer_or_session_token": {
        "bearer header": ("bearer|access|acces|acceso|accesso|acesso|zugriff|refresh|rafraichissement|actualizacion|aggiornamento|atualizacao", ""),
        "session cookie": (r"jsessionid|session|sesion|sessao|sitzung|sid\b", "JSESSIONID"), "PHP session": (r"phpsessid|session|sesion|sessao|sitzung|sid\b", "PHPSESSID"),
    },
    "secret_url_token": {
        "reset link": ("reset|reinitialis|restablec|zuruck|reimposta|redefin", ""), "signed URL": ("x-amz|sign|firma|assinatura", "X-Amz-Signature"),
        "Azure SAS": (r"sig\b", "sig"), "invite link": ("invit|einlad|convite", ""), "": ("^lien|^enlace|^link|^url|^einladungslink", ""),
    },
    "webhook_url": {"Slack": ("slack", ""), "Discord": ("discord", ""), "Teams": ("teams", "")},
    "ssh_or_pgp_private_key": {"OpenSSH": ("ssh|id_rsa|identity|putty|ppk", ""), "PGP": ("pgp|gpg", "")},
    "wallet_private_key": {"Bitcoin WIF": ("bitcoin|wif", "WIF"), "Ethereum": ("ethereum", "")},
    "vpn_or_tunnel_key": {
        "WireGuard": ("wireguard|privatekey", "PrivateKey"), "age": (r"age\b", "AGE-SECRET-KEY"),
        "": ("preshared|pre-shared|psk|partagee|precondivisa|geteilter", ""),
    },
    "encoded_secret_material": {
        "Kubernetes Secret value": ("tls|kubernetes|secret", "tls.key"), "kubeconfig": ("client", "client-key-data"), "": ("keystore|magasin|^data$", ""),
    },
    "disk_recovery_key": {"BitLocker": ("bitlocker", ""), "FileVault": ("filevault", ""), "": (r"id\b|identificador", "")},
    "hostname_personal_device": {
        **dict.fromkeys(("with a name", "with a login", "Windows default"), (r"computer|ordinateur|pc\b|equipo|ordenador|rechner|computador|host", "")),
        "phone": ("mobile|phone|handy|movil|telemovel|celular|aparelho", ""),
    },
    # build round 5: each format with a key that this module holds, for a file with English keys. The patterns hold the words of the pool
    # labels of the six languages (label run of 2026-11-26): a label of one product or part stands over no value of another one.
    "access_code_long": dict.fromkeys(("8 digits", "9 digits", "10 digits", "12 digits"), ("code|codigo|codice", "access_code")),
    "device_pairing_or_setup_code": {
        "Bluetooth passkey": ("bluetooth|passkey|pair|code|codigo|codice|kopplung", "pairing_code"),
        "device login code": ("pair|code|codigo|codice|kopplung", "pairing_code"),
        "": ("wps|homekit", ""),  # formats that no source confirmed: not made
    },
    "eprescription_access_code": {"DE E-Rezept": ("access|zugriff|zugang|code", "access_code"), "IT PIN-NRBE": ("pin|nrbe|ricetta|codice|accesso", "pin_nrbe")},
    "basic_auth_encoded": {
        "basic auth header": ("authorization|autorizacion|autorizzazione|autorizacao|header|cabecalho|basic|basique", "Authorization"),
        "Docker config": (r"docker|auth\b(?![- ]header)", "auth"), "npm": ("npm|_auth", "_auth"),
    },
    "oauth_client_secret": {**dict.fromkeys(("40 hex", "letters and digits"), ("client|secret|oauth", "client_secret")), "": ("google", "")},
    "identity_provider_token": {
        "Okta": ("okta|ssws", "OKTA_API_TOKEN"),
        # the access and refresh tokens of an OAuth login (Google ya29. and 1//): not made
        "": ("google|oauth|access|acces|acceso|accesso|acesso|zugriff|refresh|actualis|actualiz|aktualisier|aggiornamento", ""),
    },
    "secret_manager_token": {
        "Vault batch": ("vault", "VAULT_TOKEN"), "Vault legacy": ("vault|token de servicio", "VAULT_TOKEN"), "Doppler": ("doppler", "DOPPLER_TOKEN"),
        # 'service account token' is the name of the 1Password token
        "1Password": ("1password|onepassword|op_|service.account|compte de service|cuenta de servicio|account di servizio|conta de servico", "op_service_account_token"),
    },
    "totp_seed_or_otpauth_uri": {
        "otpauth URI": ("totp|otp|secret|seed", "totp_secret"), "Base32": ("totp|otp|secret|seed", "TOTP_SECRET"),
        "setup key": ("setup|key|cle|clave|schlussel|chiave|chave|config|einricht", "setup_key"),
        "": ("otpauth", ""),  # the name of the whole URI: a field holds the seed alone
    },
    "master_or_unseal_key": {
        "Vault unseal key": ("unseal|vault|descellement|deverrouillage|desbloqueo|entsiegelung|sblocco|desbloqueio", "Unseal Key"),
        "Rails master key": ("rails|master|maitresse|principale|maestra|mestra", "RAILS_MASTER_KEY"),
        "": ("unseal_keys", ""),  # the key of the list of all unseal keys
    },
    "pem_private_key_escaped_one_line": {
        **dict.fromkeys(("in an environment variable", "in a JSON or YAML string"), ("private|key|pem", "private_key")), "": ("ssh", ""),
    },
    "one_line_private_key_other_format": {"age identity": (r"age\b|sops", "SOPS_AGE_KEY"), "": ("nostr|stellar|seed|graine", "")},  # Nostr, Stellar: not made
    "medical_device_serial_or_udi": {
        **dict.fromkeys(("GS1 UDI with a serial part", "GS1 UDI with production date"), ("udi|device|dispositi|produkt|gerat", "UDI")),
        "": (r"udi[-_ ][dp]i\b", ""),  # the name of one half (device identifier, production identifier) of the full string
    },
}

# ---------- from a format to a Made ----------


def _names(pattern: str, label: str) -> bool:
    """True if a field label holds a word of the pattern, at the start of a word."""
    return re.search(rf"(?<![a-z])(?:{pattern})", latin(label).lower()) is not None


def _of_format(entity_type_id: str, description: str, held: tuple[str, ...], labels: tuple[str, ...]) -> tuple[str, ...]:
    """The field labels that fit one format: the labels that this module holds for it (`held`, FORMAT_NAMES), then the labels of the list
    that name this format or no format at all."""
    names = dict(FORMAT_NAMES.get(entity_type_id, {}))
    unfit = names.pop("", ("(?!)", ""))[0]  # '(?!)' matches nothing
    own = [name for start, name in names.items() if description.startswith(start)]
    fitting = [label for label in labels if not _names(unfit, label)
               and (any(_names(pattern, label) for pattern, _ in own) or not any(_names(pattern, label) for pattern, _ in names.values()))]
    return tuple(dict.fromkeys([*held, *(label for _, label in own if label), *fitting]))


@functools.cache
def _labels(entity_type_id: str, description: str, held: tuple[str, ...], lang: str, country: str) -> tuple[str, ...]:
    """The field labels of the entity type that fit one format (_of_format): those of this module, and those of the pool of the language and
    the country."""
    return _of_format(entity_type_id, description, held, field_labels(entity_type_id, lang, country))


@functools.cache
def _english_labels(entity_type_id: str, description: str) -> tuple[str, ...]:
    """The English field labels that fit one format: the keys of a sheet with English keys (common.labels_for, D18)."""
    return _of_format(entity_type_id, description, (), english_labels(entity_type_id))


def _label(entity_type_id: str, description: str, shown: Shown, rng: random.Random, context: Context) -> str:
    """One field label of the format that the sheet can show (common.labels_for: the domain and the label style of the sheet). In a text
    that people write, a key name with '_' is used only when the format has no other label. In a file of a fixed syntax the label is the
    tag of the syntax for the value (registry_finance.syntax_tags: 'uid' in a directory export, 'URL' in a calendar file)."""
    tags, first = syntax_tags(context, entity_type_id, description, shown.value), context.column.get(entity_type_id)
    if tags:
        return first.cue if first is not None and first.cue in tags else rng.choice(tags)
    candidates, english = _labels(entity_type_id, description, shown.labels, context.lang, context.country), _english_labels(entity_type_id, description)
    if not candidates:
        raise ValueError(f"{entity_type_id}: no field label for the format {description!r} in {context.lang} and {context.country}")
    if context.domain:
        candidates, english = (tuple(label for label in labels if all(context.domain in domains or not words.search(label) for words, domains in LABEL_DOMAINS))
                               for labels in (candidates, english))
        if not candidates:
            raise Unfit(f"{entity_type_id}: every field label of the format {description!r} is a word of a system, which a document of the domain "
                        f"{context.domain!r} does not show")
    labels = labels_for(candidates, context, english)  # as keys: in the one key language of the sheet (D18)
    if first is not None and first.cue in labels:  # a column has one label: the one of its first row
        return first.cue
    if context.label_style == "words" and not (context.field or context.cell) and context.layout not in CODE_LAYOUTS:
        labels = tuple(label for label in labels if "_" not in label) or labels
    return rng.choice(labels)


def _fits(entity_type_id: str, description: str, context: Context) -> bool:
    """False for a format that needs another value of the sheet or more of the pool than this document has, for a format that the
    documents of the domain do not hold (FORMAT_DOMAINS), for a format that the syntax of the file of the document does not hold
    (registry_finance.in_syntax: no Kerberos name in a directory export) and for a format that the layout of the sheet does not hold
    (FORMAT_NOT_ON_LAYOUTS). Every format fits a value that is made outside a sheet (domain "")."""
    if context.domain and any(context.domain not in domains for (type_id, start), domains in FORMAT_DOMAINS.items()
                              if type_id == entity_type_id and description.startswith(start)):
        return False
    if not in_syntax(context.document_type, entity_type_id, description):
        return False
    if context.document_type and any(context.layout in layouts for (type_id, start), layouts in FORMAT_NOT_ON_LAYOUTS.items()
                                     if type_id == entity_type_id and description.startswith(start)):
        return False
    if entity_type_id == "url_public" and description == "with query":
        return not (context.field or context.cell) or context.domain in BROWSING_DOMAINS
    if entity_type_id == "wallet_private_key" and description.startswith("Bitcoin"):
        return context.document_type not in ETHEREUM_FILES
    if entity_type_id == "hostname_internal_server" and description == "FQDN":
        return _has_company(context)
    if entity_type_id == "sim_or_porting_code" and description.startswith("FR RIO"):
        return _french_mobile(context) is not None
    if entity_type_id == "wifi_key" and description.startswith("QR payload"):
        ssid = context.values.get("wifi_ssid")  # a name of one piece, without the characters that a QR payload escapes
        return ssid is not None and not ssid.parts and re.search(r'[;,:\\"]', ssid.value) is None
    if entity_type_id == "domain_name" and description == "internationalised":
        return _has_idn_domain(context)
    return True


def _labelled(entity_type_id: str, lang: str, country: str) -> bool:
    """True if the pool holds field labels of the entity type for a document of this country and language. A country that the taxonomy gives
    to a type after the label run of the pool builder has none until the next label run (rule C11). Any other missing key is the error of a
    pool file and is not caught."""
    try:
        return bool(field_labels(entity_type_id, lang, country))
    except KeyError as missing:
        if missing.args[0] not in (entity_type_id, country):
            raise
        return False


@functools.cache
def _served(entity_type_id: str, country: str, lang: str) -> tuple[str, ...]:
    """The descriptions of the formats of the taxonomy for a document of this country and language, without the formats of a product that
    the country does not have (FORMAT_COUNTRIES). None when the language is not a language of the country (the field labels exist for the
    countries of a language only) and when the pool has no field labels of the type for the country (_labelled)."""
    if country not in taxonomy.LANGUAGE_COUNTRIES.get(lang, ()) or not _labelled(entity_type_id, lang, country):
        return ()
    descriptions = (taxonomy.description_of(form) for form in taxonomy.formats_for(entity_type_id, country, lang))
    return tuple(description for description in descriptions
                 if all(country in countries for (type_id, start), countries in FORMAT_COUNTRIES.items() if type_id == entity_type_id and description.startswith(start)))


def _serves(entity_type_id: str, country: str, lang: str) -> bool:
    return bool(_served(entity_type_id, country, lang))


def _piece(start: int, piece: str, entity_type_id: str) -> Part:
    return Part(start, start + len(piece), taxonomy.ENTITY[entity_type_id].label_class, entity_type_id)


def _value_parts(start: int, shown: Shown, entity_type_id: str) -> list[Part]:
    """The labelled pieces of a value that starts at `start`: the pieces of a split value, or one piece per line."""
    separator = "" if shown.split else "\n"
    parts = []
    for piece, piece_type in shown.split or [(line, entity_type_id) for line in shown.value.split("\n")]:
        if piece:
            parts.append(_piece(start, piece, piece_type))
        start += len(piece) + len(separator)
    return parts


def _spell(shown: Shown, entity_type_id: str) -> tuple[str, list[Part]]:
    """The syntax of a format with its strings in place, and the labelled pieces in the order of the text."""
    text, parts = "", []
    for literal, name, _spec, _conversion in string.Formatter().parse(shown.syntax):
        text += literal
        if name == "value":
            parts += _value_parts(len(text), shown, entity_type_id)
            text += shown.value
        elif name:
            piece, piece_type = shown.others[name]
            parts.append(_piece(len(text), piece, piece_type))
            text += piece
    return text, parts


def _made(entity_type_id: str, description: str, shown: Shown, rng: random.Random, context: Context) -> Made:
    """The Made of a value on the layout of the document (see the layout rule in the module text)."""
    entity_type = taxonomy.ENTITY[entity_type_id]
    in_field = context.field or context.cell
    in_syntax = bool(shown.syntax) and (shown.whole or not in_field)
    if in_syntax:
        cue = _label(entity_type_id, description, shown, rng, context) if in_field else shown.cue
        text, parts = _spell(shown, entity_type_id)
        start, end = (0, len(text)) if in_field else (parts[0].start, parts[-1].end)
    else:
        cue = _label(entity_type_id, description, shown, rng, context)
        lead = ""
        if entity_type.match == "placed_occurrence" or len(shown.value) < MIN_LENGTH:
            lead = f"{cue} " if not in_field else f"{cue} : " if context.lang == "fr" else f"{cue}: "
        text, parts = lead + shown.value, _value_parts(len(lead), shown, entity_type_id)
        start, end = parts[0].start, parts[-1].end
    if entity_type.evidence == "cue" and not cue:
        raise ValueError(f"{entity_type_id}: the format {description!r} shows no cue")
    one_span = len(parts) == 1 and (parts[0].start, parts[0].end) == (start, end)
    insert = shown.insert and in_syntax or "\n" in text or len(text) > INSERT_LENGTH
    return Made(text, start, end, description, cue, () if one_span else tuple(parts), insert, _style_of(text[start:end], entity_type.label_class))


def _style_of(value: str, label_class: str) -> str:
    """The way a value is written (Made.style). A value without a letter: its shape, each digit as a 9 ('999 999'); the numbers of an IP
    address have 1 to 3 digits, so each is one 9 ('9.9.9.9'). A value with letters: the case of its letters and the signs that it holds
    ('lower [.]'), for a secret the case alone; its letters and digits can stand at other places in the next value of the format."""
    if not any(char.isalpha() for char in value):
        shape = "".join("9" if char.isdigit() else char for char in value)
        return re.sub("9+", "9", shape) if label_class == "IP_ADDRESS" else shape
    case = "upper" if value.isupper() else "lower" if value.islower() else "mixed"
    return case if label_class in SECRET_CLASSES else f"{case} [{''.join(sorted({char for char in value if not char.isalnum()}))}]"


def _built(entity_type_id: str, fitting: list[str], rng: random.Random, context: Context) -> tuple[str, str | Shown]:
    """One of the fitting formats, drawn evenly or by DRAW_COUNTS, with a value of it. A format whose builder finds that the sheet cannot hold it (no company
    for its domain name) leaves the draw, which goes on with the other formats. Unfit when no format gives a value."""
    left, reasons = list(fitting), []
    while left:
        description = rng.choice([fits for fits in left for _ in range(DRAW_COUNTS.get((entity_type_id, fits), 1))])
        try:
            return description, FORMATS[entity_type_id][description](rng, context)
        except Unfit as unfit:
            left.remove(description)
            reasons.append(f"{description}: {unfit}")
    raise Unfit(f"{entity_type_id}: no format fits the sheet and the domain {context.domain!r} of the document" + "".join(f" ({reason})" for reason in reasons))


def _drawn(entity_type_id: str, rng: random.Random, context: Context) -> Made:
    """A value of one of the formats that the taxonomy gives the entity type for this country and language. In a column the format is the
    one of the first row, when the draw decides the format (the value decides it for a login: Shown.format)."""
    served = _served(entity_type_id, context.country, context.lang)
    first = context.column.get(entity_type_id)
    rare = [description for description in served if (entity_type_id, description) in RARE_FORMATS]
    if first is not None and first.format in served:
        if not _fits(entity_type_id, first.format, context):
            raise Unfit(f"{entity_type_id}: the format {first.format!r} of the first row of the column does not fit the sheet of the person")
        fitting = [first.format]
    elif rare and rng.random() < RARE_FORMATS[entity_type_id, rare[0]] and _fits(entity_type_id, rare[0], context):
        fitting = [rare[0]]
    else:
        fitting = [description for description in served if description not in rare and _fits(entity_type_id, description, context)]
    description, shown = _built(entity_type_id, fitting, rng, context)
    if isinstance(shown, str):
        shown = Shown(shown)
    return _made(entity_type_id, shown.format or description, shown, rng, context)


def _value(entity_type_id: str, rng: random.Random, context: Context) -> Made:
    """A value of the entity type. For a further row of a column (Context.column) it is made again, up to COLUMN_TRIES times, until it has
    the format, the cue and the style of the first row; Unfit when no draw has them."""
    if age_in_years(context) < MIN_AGES.get(entity_type_id, 0):
        raise Unfit(f"{entity_type_id}: the person is under {MIN_AGES[entity_type_id]} years old")
    first = context.column.get(entity_type_id)
    for _ in range(COLUMN_TRIES if first is not None else 1):
        made = _drawn(entity_type_id, rng, context)
        if first is None or (made.format, made.cue, made.style) == (first.format, first.cue, first.style):
            return made
    raise Unfit(f"{entity_type_id}: the person has no value that is written like the first row of the column ({first.format!r}, {first.style!r})")


for _entity_type_id in FORMATS:
    maker(_entity_type_id, serves=functools.partial(_serves, _entity_type_id), after=READS.get(_entity_type_id, ()))(functools.partial(_value, _entity_type_id))
