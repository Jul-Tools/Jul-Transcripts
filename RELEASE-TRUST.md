# Jul-Tools release trust

Jul-Transcripts 1.3.0 is **unsigned**. The executable is the same small native
Windows launcher as 1.2.1; it opens the local Python GUI. The source is included.
An unsigned executable may trigger Microsoft Defender SmartScreen or an
organization's application-control policies. Branding, an icon and a SHA-256
hash do not make the publisher verified.

## Check the download

The release includes `SHA256SUMS.txt` (one SHA-256 digest for each shipped file).
In PowerShell, from the extracted Jul-Transcripts folder:

```powershell
Get-FileHash .\Jul-Transcripts.exe -Algorithm SHA256
Get-AuthenticodeSignature .\Jul-Transcripts.exe | Format-List Status,StatusMessage,SignerCertificate
```

Compare the digest with the `Jul-Transcripts.exe` entry in the release's
manifest obtained via the trusted release channel. The digest verifies byte
integrity only if the expected digest itself is trusted. It is not a signature
and cannot establish publisher identity. The current signature status is
expected to be `NotSigned`. On a managed computer, follow the organization's
software-installation and application-control policies. Do not disable security
controls to install this application.

## Future signed releases

1. Establish the authorized Jul-Tools publisher identity and choose a trusted
   Authenticode signing provider (or an approved Microsoft Store distribution).
2. Build a reproducible distribution using an established Windows packaging
   workflow; include all notices and any approved dependency bundles.
3. Sign the completed launcher and installer using the publisher's authorized
   signing service and SHA-256 with an RFC 3161 timestamp. Never distribute
   signing credentials or embed them in source code.
4. Verify signatures on a clean Windows system, generate final release hashes,
   and publish the installer and hash through a trusted distribution channel.
5. Test SmartScreen and enterprise policy compatibility. Even a correctly
   signed new release may initially have low reputation; an ordinary valid
   signature does not override managed security policies.

This release has not completed any identity verification or certificate
issuance. No claim of a verified Jul-Tools publisher is made.

Microsoft guidance:
https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation
