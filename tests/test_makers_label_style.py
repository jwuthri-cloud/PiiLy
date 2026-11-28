"""The label styles of the maker contract (makers.labels_in_style)."""

import pytest

from piily.synth import makers

LABELS = ["Date de naissance", "dateOfBirth", "N° SS", "Né(e) le", "Straße", "api_key", "email"]


def test_words_keeps_the_labels_that_are_not_keys():
    assert makers.labels_in_style(LABELS, "words") == ("Date de naissance", "N° SS", "Né(e) le", "Straße", "email")


def test_a_key_style_takes_the_keys_of_the_list_in_that_style():
    assert makers.labels_in_style(LABELS, "snake") == ("date_of_birth", "api_key")
    assert makers.labels_in_style(LABELS, "camel") == ("dateOfBirth", "apiKey")


def test_a_list_without_a_label_of_the_wanted_kind_is_written_in_the_style():
    assert makers.labels_in_style(["Date de naissance", "Né(e) le", "Straße", "N° SS"], "snake") == ("date_de_naissance", "ne_le", "strasse", "n_ss")
    assert makers.labels_in_style(["Date de naissance", "E-mail"], "camel") == ("dateDeNaissance", "email")
    assert makers.labels_in_style(["api_key", "lastName"], "words") == ("Api key", "Last name")


def test_single_letters_in_a_row_are_one_word_of_a_key_and_a_key_reads_back_as_itself():
    """ "cUIL" read back as c + uil and "sexeALEtatCivil" as sexe + al + etat + civil: the sheet then showed a key that was not in its own style."""
    assert makers.labels_in_style(["C.U.I.L.", "Sexe à l'état civil", "Factura N.O", "N° SS", "E-mail"], "camel") == (
        "cuil", "sexeAlEtatCivil", "facturaNo", "nSs", "email")
    assert makers.labels_in_style(["C.U.I.L.", "Sexe à l'état civil"], "snake") == ("cuil", "sexe_al_etat_civil")
    for style in ("snake", "camel"):
        for key in makers.labels_in_style(["C.U.I.L.", "Sexe à l'état civil", "Factura N.O", "N° SS", "E-mail", "D.N.I. / N.I.E.", "Rue et n°", "IBAN 2"], style):
            assert makers.labels_in_style([key], style) == (key,), (key, style)


def test_a_name_with_a_capital_letter_or_a_hyphen_inside_is_one_word_of_a_key():
    """Plan of round 3: 102 of 3,000 sheets held a key like i_pv_6, whats_app, git_hub, wiFiPasswort or e_mail_address."""
    labels = ["IPv6-Adresse", "IP v6", "ip_v6", "ipv6_address", "WhatsApp", "GitHub-Token", "Wi-Fi-Passwort", "wiFiPasswort", "E-Mail", "e_mail", "publicIPv4"]
    assert [makers.labels_in_style([label], "snake")[0] for label in labels] == [
        "ipv6_adresse", "ipv6", "ipv6", "ipv6_address", "whatsapp", "github_token", "wifi_passwort", "wifi_passwort", "email", "email", "public_ipv4"]
    assert [makers.labels_in_style([label], "camel")[0] for label in labels] == [
        "ipv6Adresse", "ipv6", "ipv6", "ipv6Address", "whatsapp", "githubToken", "wifiPasswort", "wifiPasswort", "email", "email", "publicIpv4"]
    # a name starts where a word starts: the key of "Chiave API cloud" holds no iCloud and reads back as itself
    assert makers.labels_in_style(["Chiave API cloud"], "camel") == ("chiaveApiCloud",) == makers.labels_in_style(["chiaveApiCloud"], "camel")
    assert [makers.labels_in_style([label], "snake")[0] for label in ("Hotmail", "emails", "userEmail")] == ["hotmail", "emails", "user_email"]


def test_a_key_keeps_the_digits_of_a_word_and_writes_an_umlaut_with_two_letters():
    """Plan of round 3: "geandert_am" for "Geändert am", and the key ipv6_address of a list came out as ipv_6_address."""
    assert makers.labels_in_style(["Geändert am", "Gültig bis", "Antigüedad", "Größe"], "snake") == ("geaendert_am", "gueltig_bis", "antiguedad", "groesse")
    assert makers.labels_in_style(["address_line2", "sha256Hash", "IMEI 2", "IBAN 2"], "snake") == ("address_line2", "sha256_hash")
    assert makers.labels_in_style(["IMEI 2", "Adresse 2"], "snake") == ("imei_2", "adresse_2")
    for style in ("snake", "camel"):
        for key in makers.labels_in_style(["Geändert am", "IMEI 2", "IPv6-Adresse", "Wi-Fi-Passwort", "E-Mail", "Adresse 2"], style):
            assert makers.labels_in_style([key], style) == (key,), (key, style)


def test_a_label_without_a_word_and_an_unknown_style_are_errors():
    with pytest.raises(ValueError, match="no word"):
        makers.labels_in_style(["—"], "snake")
    with pytest.raises(ValueError, match="not a label style"):
        makers.labels_in_style(LABELS, "kebab")
