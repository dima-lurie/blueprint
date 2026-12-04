# Security policy

## Report a vulnerability

Please report a vulnerability privately, not in an issue or a pull request: on the repo's Security tab, choose **Report a vulnerability**, or go straight to [the form](https://github.com/dima-lurie/blueprint/security/advisories/new). Only I can read what you send there. Say what you found, how to reproduce it, and which version you ran.

## What is covered

The plugin, the folder [`plugin/`](plugin/): what a user installs, which today is the `blueprint` launcher and its command-line tool. Only the latest release is looked at, and a fix ships in a new release; an older one is not patched. The rest of the repo does not ship with the plugin, and is not covered.

Blueprint is not usable yet (see the [README](README.md)), so no one should depend on it today.

## What to expect

Blueprint is a one-person project. I read every report, but I cannot promise a time to answer it or to fix what it finds.
