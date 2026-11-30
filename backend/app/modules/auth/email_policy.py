PERSONAL_EMAIL_DOMAINS = {
    "aol.com",
    "fastmail.com",
    "gmail.com",
    "googlemail.com",
    "gmx.com",
    "hotmail.com",
    "hotmail.co.uk",
    "icloud.com",
    "live.com",
    "live.co.uk",
    "mail.com",
    "me.com",
    "msn.com",
    "outlook.com",
    "outlook.co.uk",
    "pm.me",
    "proton.me",
    "protonmail.com",
    "yahoo.com",
    "yahoo.co.uk",
    "yahoo.co.in",
    "yahoo.ca",
    "yahoo.com.au",
    "yandex.com",
    "yandex.ru",
}


def is_company_email(email: str) -> bool:
    domain = email.rsplit("@", maxsplit=1)[-1].lower()
    return domain not in PERSONAL_EMAIL_DOMAINS
