# winget manifest

`manifests/` mirrors the layout of
[microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs). To publish a
version, copy its folder into a fork of that repository and open a pull request.

Check it locally first:

```
winget validate winget/manifests/m/Matthew-Garay/WeftScan/5.3.0
winget install --manifest winget/manifests/m/Matthew-Garay/WeftScan/5.3.0
```

For a new release, copy the folder, change the version, URL, date and
`InstallerSha256` (`Get-FileHash WeftScan.exe`).
