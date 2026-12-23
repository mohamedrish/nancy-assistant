import subprocess

PHONE_LINK = "Microsoft.YourPhone_8wekyb3d8bbwe"
WHATSAPP = "5319275A.WhatsAppDesktop_cv1g1gvanyjgm"

# Opens a URI in one specific Store app via the WinRT Launcher. Plain os.startfile()
# isn't enough here: both WhatsApp and Phone Link register tel: links, so Windows would
# pop up a "which app?" chooser instead of placing the call.
_LAUNCH_SCRIPT = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.System.Launcher, Windows.System, ContentType=WindowsRuntime]
$null = [Windows.System.LauncherOptions, Windows.System, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$opts = [Windows.System.LauncherOptions]::new()
$opts.TargetApplicationPackageFamilyName = $env:LAUNCH_PFN
$op = [Windows.System.Launcher]::LaunchUriAsync([Uri]$env:LAUNCH_URI, $opts)
$task = $asTask.MakeGenericMethod([bool]).Invoke($null, @($op))
$task.Wait()
if ($task.Result) { 'ok' } else { 'failed' }
"""


def launch_uri_in_app(uri: str, package_family_name: str) -> bool:
    import os

    env = dict(os.environ, LAUNCH_URI=uri, LAUNCH_PFN=package_family_name)
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _LAUNCH_SCRIPT],
        capture_output=True, text=True, timeout=30, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return result.stdout.strip().endswith("ok")
