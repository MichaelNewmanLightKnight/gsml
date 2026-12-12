# Project rules

- Keep cPanel SPA fallback rules in `public/.htaccess` compatible with Apache 2.4, terminate rewriting with `END`, and require an existing root entry file before fallback; this prevents repeated internal rewriting and missing-entry loops in exported sites.
- Test hosting rules against a temporary Apache server with `nix shell nixpkgs#apacheHttpd -c python3 -m unittest discover -s tests`; a client-side preview cannot validate cPanel rewrite behavior.