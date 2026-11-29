# Security

Please report a vulnerability privately with **Security > Report a vulnerability** on GitHub,
not in a public issue.

How the app protects you:

- The server listens on `127.0.0.1` only, checks the host name, and refuses changes that do not
  come from its own page. It has no login, so do not expose it to a network.
- API keys are stored unencrypted in `.env`, readable only by your user account. They are never
  sent to the page, and each key is sent only to its own service.
- Service addresses must use `https://`, except on your own computer.

If you ever commit a key by accident, revoke it at the service straight away. Deleting the commit
is not enough.
