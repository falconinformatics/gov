# Security

## Report a problem

If you find a security problem in GOV, please email [info@falconinformatics.com](mailto:info@falconinformatics.com). Do not open a public issue, so there is time to fix it first.

Please include:

- what the problem is and what someone could do with it
- the steps to see it happen
- your GOV version (`python -m gov --version`), Python version and operating system

## Supported versions

Security fixes go into the newest release. Update with `pip install --upgrade gov`.

## How GOV protects you

- The server only answers on your own computer, and only through the private address it prints.
- Passwords are stored as salted hashes, never as text.
- API keys are kept in a file on your computer and sent only to the portal they belong to.
- Web content made by notebook output from other libraries is shown in a locked frame that cannot run scripts.

Notebooks run Python with your own permissions, as in Jupyter. Only run notebooks you trust.
