# Security policy

DeskGet downloads files from the internet and saves them on your computer, so we take security seriously.

## Reporting a vulnerability

Please **don't** open a public issue. Report it privately through GitHub:
**[Report a vulnerability](https://github.com/ChromaDiv/deskget/security/advisories/new)**.

Include what you found, how to reproduce it, and what an attacker could do with it. You'll get a reply as soon as possible, and credit in the release notes if you'd like.

## Supported versions

Only the [latest release](https://github.com/ChromaDiv/deskget/releases/latest) gets security fixes.

## How DeskGet protects you

- The window talks to DeskGet's core over `127.0.0.1` only. Every request needs a random token made at each start, and requests naming any other host are refused, so web pages can't drive DeskGet.
- The browser helper only accepts messages from the DeskGet extension (its ID is fixed in the manifest) and only passes on `http` and `https` links.
- Nothing is started without you: links from the browser open a confirm window first.
- Files are written as `.ddmpart` and only get their real name once complete (and, when you give one, after the checksum matches).
- DeskGet never runs what it downloads. Opening a finished file is always your click.
