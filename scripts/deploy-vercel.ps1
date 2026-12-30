# This script used to publish straight to production. It no longer deploys anything.
param([Parameter(ValueFromRemainingArguments = $true)] $Ignored)

[Console]::Error.WriteLine("This script does not deploy. Follow the Release section in CLAUDE.md:")
[Console]::Error.WriteLine("test one commit on staging, wait for GO LIVE, then deploy that exact commit.")
exit 1
