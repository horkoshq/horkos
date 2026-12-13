"""The access token's error codes: the server's refusals (auth.*) and the CLI's (client.*).

Every refusal names what was missing and the command that fixes it. None ever holds a credential.
See docs/guides/signing-in.md, whose "It says unauthorized" table matches these.
"""

from horkos.errors.entry import ErrorCode, entry

OPEN = "run horkos open to sign the browser in again."
AGAIN = "run the command again: the CLI reads the new token itself."

# fmt: off
ACCESS_ENTRIES: tuple[tuple[str, ErrorCode], ...] = (
    entry("auth.missing", "The request has no access token",
          "The server answered 401: every request but the sign-in page and /healthz needs the "
          "room's access token or a browser session, in the Authorization header.",
          ("A script or tool sent no Authorization: Bearer header.",
           "A browser that hasn't signed in."),
          ("from a browser, run horkos open.",
           'from a script, send -H "Authorization: Bearer $(cat "$(horkos token path)")".')),
    entry("auth.invalid", "The access token or session isn't this server's",
          "The server answered 401: the credential sent isn't its access token or a live "
          "browser session.",
          ("The server restarted: it makes a new token at each start.",
           "Someone ran horkos token rotate.", "The browser signed out."),
          (AGAIN, OPEN)),
    entry("auth.session-expired", "The browser session ended",
          "The server answered 401: this browser session went unused for "
          "server.session_idle_hours, 12 by default.",
          ("The tab was left unused overnight.",),
          (OPEN, "raise server.session_idle_hours, up to 168, for longer sessions.")),
    entry("auth.in-url", "A credential was in the address",
          "The server answered 400: a credential goes in the Authorization header, never in the "
          "URL, where logs, history and Referer headers keep it.",
          ("A script put the token in a query string such as ?access_token=.",),
          ("send it as an Authorization: Bearer header.",
           "run horkos token rotate if the address was shared or logged.")),
    entry("auth.token-only", "Only the access token can do this",
          "The server answered 403: making sign-in codes and rotating the token need the access "
          "token itself, so a stolen browser session can't make more or lock you out.",
          ("A browser session asked to make a sign-in code or rotate the token.",),
          ("run horkos open or horkos token rotate, which use the access token.",)),
    entry("auth.code-invalid", "The sign-in link was used or is too old",
          "A sign-in code works once, within 60 seconds, and this one was spent, expired or "
          "never made by this server.",
          ("The link was opened twice.", "More than a minute passed.",
           "The server restarted after the link was made."),
          ("run horkos open again.",)),
    entry("auth.cant-write-token", "The server can't write its access token",
          "The server stopped before listening: it couldn't write the token file, or the file "
          "wouldn't be readable by you alone.",
          ("The state folder isn't yours, or is read-only.",
           "On Windows, the state folder is outside your user profile."),
          ("check the folder the error names, or set paths.state to a folder in your home.",)),
    entry("client.no-server", "No server runs for this project",
          "The command needs the room server, and no server holds this project's state folder.",
          ("The server isn't started.", "It runs for another project or another --ledger."),
          ("start one with horkos serve.",)),
    entry("client.token-missing", "The CLI can't read the access token",
          "The token file is missing, unreadable or doesn't hold a token.",
          ("A server older than this CLI.", "You're not the user who started the server.",
           "The server crashed and another start is under way."),
          ("restart the server with horkos stop and horkos serve.",)),
    entry("client.token-unsafe", "The access token file isn't safe",
          "The token file is a link, belongs to another user, or others can read it, so the CLI "
          "refuses to use it.",
          ("Its permissions were changed.", "Someone else put a file there."),
          ("stop the server, delete the file or run chmod 600 on it, then start the server.",)),
    entry("client.refused", "The server refused the CLI's token",
          "The server answered 401 to the token the CLI read: usually a server that restarted "
          "while the command ran.",
          ("The server restarted.", "Someone ran horkos token rotate at that moment."),
          (AGAIN,)),
    entry("client.bad-url", "The sign-in address isn't the room's",
          "horkos open makes a sign-in link only for the server's own address, or a name in "
          "server.allowed_hosts, so a code is never made for an address the room doesn't answer.",
          ("A typo in --url.", "Your proxy's name isn't in server.allowed_hosts.",
           "The server listens on a socket only, so it has no address of its own for a browser."),
          ("pass --url with the address you open the room at.",
           "add your proxy's name to server.allowed_hosts.")),
    entry("client.cant-connect", "The CLI can't reach the server",
          "The server holds the state folder, but its address didn't answer, or answered "
          "something that isn't the room.",
          ("The server is stopping or starting.", "A firewall or a full system."),
          ("run horkos token check for the address and the reason.",)),
)
# fmt: on
