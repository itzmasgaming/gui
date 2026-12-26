# MAS GUI for Windows (PowerShell 5.1+). Uses the same Discord bot as mas-backuper-ultra.
$SourceUrl = 'https://raw.githubusercontent.com/itzmasgaming/gui/main/mas-backuper-ultra'
$Data = Join-Path $env:USERPROFILE '.mas-backup'
$Py   = Join-Path $Data 'venv\Scripts\python.exe'
$Bot  = Join-Path $Data 'mas_backup_bot.py'
$Win  = Join-Path $Data 'mas_win.py'
$Pid_ = Join-Path $Data 'bot.pid'
$env:MAS_DATA_DIR = $Data
$env:PYTHONUTF8 = '1'

$Adapter = @'
import asyncio, os, stat, sys
import mas_backup_bot as bot

SKIP_NAMES = {"$recycle.bin", "system volume information", "pagefile.sys",
              "hiberfil.sys", "swapfile.sys", "dumpstack.log.tmp"}

def real(p):
    parts = [x for x in p.split("/") if x]
    if not parts or len(parts[0]) != 1 or ".." in parts:
        raise ValueError("not a Windows backup path: " + p)
    return "\\\\?\\" + parts[0] + ":\\" + "\\".join(parts[1:])

def skipped(full):
    low = full.lower().split("/")[2:]
    if not low:
        return False
    if low[0] == "windows" or any(x in SKIP_NAMES for x in low):
        return True
    return "/appdata/local/temp/" in full.lower() + "/"

class WinSFTP(bot.LocalSFTP):
    async def readdir(self, p):
        def scan():
            out = []
            with os.scandir(real(p)) as it:
                for e in it:
                    try:
                        st = os.lstat(e.path)
                    except OSError:
                        continue
                    # skip links and junctions so the scan cannot loop
                    if getattr(st, "st_reparse_tag", 0) in (0xA0000003, 0xA000000C):
                        continue
                    if not skipped(p.rstrip("/") + "/" + e.name):
                        out.append(bot._Entry(e.name, st))
            return out
        return await asyncio.to_thread(scan)
    def open(self, p, mode):
        if any(c in mode for c in "wax+"):
            need_write()
        return super().open(real(p), mode)
    async def isdir(self, p): return await super().isdir(real(p))
    async def makedirs(self, p, exist_ok=True):
        need_write(); await super().makedirs(real(p), exist_ok)
    async def posix_rename(self, a, b):
        need_write(); await super().posix_rename(real(a), real(b))
    async def chmod(self, p, m):
        need_write(); await super().chmod(real(p), m)
    async def utime(self, p, t):
        need_write(); await super().utime(real(p), t)
    async def remove(self, p):
        need_write(); await super().remove(real(p))

def need_write():
    if not bot.load_cfg().get("win_write", False):
        raise PermissionError("PC is read-only. Turn on full access in the Windows menu (option 9).")

original_walk = bot.walk

async def walk(sftp, root, excl):
    if root != "/" or not isinstance(sftp, WinSFTP):
        async for item in original_walk(sftp, root, excl):
            yield item
        return
    for r in bot.load_cfg().get("win_roots", []):
        async for item in original_walk(sftp, r, excl):
            yield item

async def no_update(client):   # the hosted updater is Linux only; use menu option 7
    return

trigger = bot.DATA_DIR / "backup.now"

async def watch_trigger(client):
    await client.wait_until_ready()
    while not client.is_closed():
        if trigger.exists():
            n = int(trigger.read_text().strip())
            trigger.unlink()
            guild = client.get_guild(client.gid)
            if guild:
                talk = await bot.ensure_talk(guild)
                await bot.backup_job(client, talk, guild, [n])
        await asyncio.sleep(5)

original_hook = bot.Bot.setup_hook

async def setup_hook(self):
    await original_hook(self)
    self._trigger_task = asyncio.create_task(watch_trigger(self))

bot.LocalSFTP = WinSFTP
bot.walk = walk
bot.update_loop = no_update
bot.Bot.setup_hook = setup_hook

if __name__ == "__main__":
    if sys.argv[1:] == ["roots"]:
        cfg = bot.load_cfg()
        cfg["win_roots"] = [x for x in os.environ["MAS_ROOTS"].split("|") if x]
        bot.save_cfg(cfg)
        sys.exit(0)
    if sys.argv[1:2] == ["access"]:
        cfg = bot.load_cfg()
        cfg["win_write"] = sys.argv[2] == "full"
        bot.save_cfg(cfg)
        sys.exit(0)
    sys.exit(bot.main())
'@

function Say($t, $c = 'Gray') { Write-Host "  $t" -ForegroundColor $c }
function Pause_ { Write-Host; [void](Read-Host '  Press Enter to continue') }
function Header($t) {
    Clear-Host
    Write-Host
    Say '+--------------------------------------------+' Red
    Say '                 * MAS GUI *' Cyan
    Say ("                 " + $t) DarkCyan
    Say '                 ItzMASGaming' Yellow
    Say '+--------------------------------------------+' Red
    if (Running) { Say 'Bot: running' Green } else { Say 'Bot: stopped' Red }
    if (Full-Access) { Say 'PC access: FULL (restore can write files)' Yellow } else { Say 'PC access: read-only' Green }
    Write-Host
}

function Running {
    if (-not (Test-Path $Pid_)) { return $false }
    $p = Get-Process -Id (Get-Content $Pid_) -ErrorAction SilentlyContinue
    return [bool]($p -and $p.ProcessName -like 'python*')
}
function Run-Bot { & $Py $Win @args }
function Full-Access {
    $c = Join-Path $Data 'config.json'
    return (Test-Path $c) -and [bool](Select-String -Path $c -Pattern '"win_write": *true' -Quiet)
}
function Has-Setup {
    $c = Join-Path $Data 'config.json'
    return (Test-Path $c) -and [bool](Select-String -Path $c -Pattern '"guild_id"' -Quiet)
}

function Find-Python {
    foreach ($n in 'py', 'python') {
        if (Get-Command $n -ErrorAction SilentlyContinue) {
            & $n -c "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { return $n }
        }
    }
}

function Get-BotCode {
    Say 'Downloading the bot code...'
    $text = (Invoke-RestMethod "$SourceUrl`?$(Get-Random)") -replace "`r", ''
    $m = [regex]::Match($text, "(?ms)^cat > `"\`$BOT`" <<'MAS_BOT_EOF'\n(.*?)^MAS_BOT_EOF$")
    if (-not $m.Success) { throw 'Could not find the bot code inside the script.' }
    [IO.File]::WriteAllText($Bot, $m.Groups[1].Value)
}

function Ensure-Env {
    New-Item -ItemType Directory -Force $Data | Out-Null
    if (-not (Test-Path $Py)) {
        $sys = Find-Python
        if (-not $sys) {
            if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
                Say 'Install Python 3.12 from python.org, then run this again.' Red; return $false
            }
            $a = Read-Host '  Python is missing. Install it now? (y/n)'
            if ($a -ne 'y') { return $false }
            winget install -e --id Python.Python.3.12
            Say 'Close this window, open a new one and run the command again.' Yellow
            return $false
        }
        Say 'Creating Python environment...'
        & $sys -m venv (Join-Path $Data 'venv')
    }
    & $Py -c "import discord, asyncssh" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Say 'Installing discord.py + asyncssh...'
        & $Py -m pip install -q -U discord.py asyncssh
        if ($LASTEXITCODE -ne 0) { Say 'pip install failed.' Red; return $false }
    }
    try { if (-not (Test-Path $Bot)) { Get-BotCode } }
    catch { Say "$_" Red; return $false }
    [IO.File]::WriteAllText($Win, $Adapter)
    return $true
}

function Stop-Bot {
    if (Running) { Stop-Process -Id (Get-Content $Pid_) -Force }
    Remove-Item $Pid_ -ErrorAction SilentlyContinue
}
function Start-Bot {
    if (Running) { return }
    if (-not (Has-Setup)) { Say 'Run option 1 first.' Red; return }
    $p = Start-Process $Py -ArgumentList "`"$Win`" run" -WindowStyle Minimized -PassThru
    Set-Content $Pid_ $p.Id
    Start-Sleep 3
    if (Running) { Say 'Bot started (minimized window). Keep the PC on while it works.' Green }
    else { Say "Bot stopped right away. See $Data\bot.log" Red }
}

function Setup-Discord {
    Header 'Setup Discord Bot'
    if (-not (Ensure-Env)) { return }
    Say 'Use a NEW bot and a NEW empty server, not the ones from your Ubuntu VPS.' Yellow
    Say '1) https://discord.com/developers/applications'
    Say '2) New app > Bot tab > enable Server Members Intent > copy the token'
    $sec = Read-Host '  Bot token' -AsSecureString
    $env:MAS_TOKEN = [Net.NetworkCredential]::new('', $sec).Password
    Run-Bot set-token
    Remove-Item Env:MAS_TOKEN
    if ($LASTEXITCODE -ne 0) { return }
    Say 'Invite the bot with this link, then move its role to the top:'
    Run-Bot invite
    [void](Read-Host '  Press Enter once the bot has joined')
    $gid_ = Read-Host '  Server ID'
    if ($gid_ -notmatch '^\d{17,20}$') { Say 'Not a server ID.' Red; return }
    $env:MAS_GUILD = $gid_
    Run-Bot set-guild
    Run-Bot inspect
    if ($LASTEXITCODE -eq 4) {
        Say 'Backup data found. Nothing was deleted.' Green
        Run-Bot protect
    } elseif ($LASTEXITCODE -eq 0) {
        Say 'This server will be WIPED: all channels deleted, all other members removed.' Red
        if ((Read-Host '  Type the server ID again to confirm') -ne $gid_) { Say 'Cancelled.' Yellow; return }
        Run-Bot wipe
        if ($LASTEXITCODE -ne 0) { return }
    } else { Say 'Could not check the server.' Red; return }
    Start-Bot
}

function To-Virtual($path) {
    return '/' + $path.Substring(0,1).ToUpper() + ($path.Substring(2) -replace '\\', '/').TrimEnd('/')
}

function Choose-Target {
    $drives = @([IO.DriveInfo]::GetDrives() | Where-Object { $_.IsReady -and ($_.DriveType -eq 'Fixed' -or $_.DriveType -eq 'Removable') })
    Say 'What do you want to back up?'
    Say '1) Whole PC (all drives)'
    Say '2) Only one drive'
    $c = Read-Host '  Choose'
    if ($c -eq '1') { return @($drives | ForEach-Object { To-Virtual $_.Name }) }
    if ($c -ne '2') { return }
    for ($i = 0; $i -lt $drives.Count; $i++) {
        Say ("{0}) {1}  {2:N0} GB used" -f ($i+1), $drives[$i].Name, (($drives[$i].TotalSize - $drives[$i].TotalFreeSpace) / 1GB))
    }
    $n = 0
    if (-not [int]::TryParse((Read-Host '  Drive number'), [ref]$n) -or $n -lt 1 -or $n -gt $drives.Count) { return }
    $root = $drives[$n-1].Name
    Say '1) Whole drive'
    Say '2) One folder inside it'
    $c = Read-Host '  Choose'
    if ($c -eq '1') { return (To-Virtual $root) }
    if ($c -ne '2') { return }
    $f = (Read-Host "  Folder (example: $root`Users\$env:USERNAME\Documents)").Trim('"', ' ')
    if ($f -notmatch '^[A-Za-z]:') { $f = Join-Path $root $f }
    if (-not $f.StartsWith($root, 'OrdinalIgnoreCase') -or -not (Test-Path -LiteralPath $f -PathType Container)) {
        Say 'That folder is not on this drive.' Red; return
    }
    return (To-Virtual (Get-Item -LiteralPath $f -Force).FullName)
}

function Backup-Now {
    Header 'Back up now'
    if (-not (Has-Setup)) { Say 'Run option 1 first.' Red; return }
    if (-not (Ensure-Env)) { return }
    $roots = @(Choose-Target)
    if (-not $roots) { Say 'Nothing selected.' Yellow; return }
    Write-Host
    Say ('Selected: ' + ($roots -join ', ')) Cyan
    Say 'Files are uploaded to your Discord server WITHOUT encryption,' Yellow
    Say 'including any saved passwords or keys inside the selection.' Yellow
    if ((Read-Host '  Start? (y/n)') -ne 'y') { return }
    $env:MAS_ROOTS = $roots -join '|'
    Run-Bot roots
    $num = (Run-Bot add-local | Select-Object -Last 1)
    Start-Bot
    if (Running) {
        Set-Content (Join-Path $Data 'backup.now') $num
        Say "Backup of vps-$num requested. Watch progress in #talk-cmds-here." Green
    }
}

function Main-Server {
    Header 'Main Server'
    if (-not (Has-Setup) -or -not (Ensure-Env)) { Say 'Run option 1 first.' Red; return }
    Say 'Invite the bot to your main server:'
    Run-Bot invite
    $m = Read-Host '  Main server ID'
    if ($m -notmatch '^\d{17,20}$') { Say 'Not a server ID.' Red; return }
    $env:MAS_MAIN_GUILD = $m
    Run-Bot set-main-guild
    if ($LASTEXITCODE -eq 0) { Say 'Saved. Stop and start the bot to apply.' Green }
}

function Auto-Backup {
    while ($true) {
        Header 'Auto Backup'
        Say '1) Setup Discord bot'
        Say '2) Back up now (PC / drive / folder)'
        Say '3) Bot status / logs'
        Say '4) Main server'
        Say '5) Start bot'
        Say '6) Stop bot'
        Say '7) Update bot'
        Say '8) Ultra Storage on/off'
        Say '9) PC access: read-only / full'
        Say '0) Back'
        switch (Read-Host '  Select an option') {
            '1' { Setup-Discord; Pause_ }
            '2' { Backup-Now; Pause_ }
            '3' { $l = Join-Path $Data 'bot.log'; if (Test-Path $l) { Get-Content $l -Tail 15 } else { Say 'No log yet.' }; Pause_ }
            '4' { Main-Server; Pause_ }
            '5' { if (Ensure-Env) { Start-Bot }; Pause_ }
            '6' { Stop-Bot; Say 'Bot stopped.'; Pause_ }
            '7' { if (Ensure-Env) { $was = Running; Stop-Bot; try { Get-BotCode; Say 'Updated.' Green } catch { Say "$_" Red }; if ($was) { Start-Bot } }; Pause_ }
            '8' { if (Ensure-Env) { Say 'Ultra Storage is now:'; Run-Bot ultra toggle }; Pause_ }
            '9' {
                if (Ensure-Env) {
                    if (Full-Access) { Run-Bot access read; Say 'Now read-only.' Green }
                    else {
                        Say 'Full access lets a restore create, overwrite and replace files on this PC.' Yellow
                        if ((Read-Host '  Type YES to allow') -ceq 'YES') { Run-Bot access full; Say 'Full access is on.' Yellow }
                    }
                }
                Pause_
            }
            '0' { return }
        }
    }
}

function Mas-Main {
    while ($true) {
        Header 'Pterodactyl Panel Toolkit'
        Say '1) Auto Backup'
        Say '2) Coming soon'
        Say '3) Version'
        Say '0) Exit'
        switch (Read-Host '  Select an option') {
            '1' { Auto-Backup }
            '2' { Say 'Coming soon...' Yellow; Start-Sleep 1 }
            '3' { $v = if (Test-Path $Bot) { (Select-String -Path $Bot -Pattern '^VERSION = "(.+)"').Matches[0].Groups[1].Value } else { 'not installed yet' }; Say "Bot version: $v"; Pause_ }
            '0' { return }
        }
    }
}

Mas-Main
