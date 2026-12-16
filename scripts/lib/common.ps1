# Общие функции: консоль, чтение conf.env, HTTP JSON.
# Подключается через dot-source из скриптов в scripts\.

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Set-Utf8Console {
    try {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
        $global:OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    } catch { }
}

function Read-ConfFile {
    param([Parameter(Mandatory = $true)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Файл конфигурации не найден: $Path"
    }

    $result = [ordered]@{}
    foreach ($raw in Get-Content -LiteralPath $Path -Encoding UTF8) {
        $line = $raw.Trim()
        if ($line -eq '' -or $line.StartsWith('#')) { continue }

        $eq = $line.IndexOf('=')
        if ($eq -lt 1) { continue }

        $key = $line.Substring(0, $eq).Trim()
        $val = $line.Substring($eq + 1).Trim()

        if ($val.Length -ge 2) {
            $quote = $val[0]
            if (($quote -eq '"' -or $quote -eq "'") -and $val[$val.Length - 1] -eq $quote) {
                $val = $val.Substring(1, $val.Length - 2)
            } else {
                $comment = $val.IndexOf(' #')
                if ($comment -ge 0) { $val = $val.Substring(0, $comment).TrimEnd() }
            }
        }

        $result[$key] = $val
    }

    return $result
}

function Get-ConfValue {
    param($Conf, [string]$Key)

    if ($null -eq $Conf) { return '' }
    if ($Conf.Contains($Key)) { return [string]$Conf[$Key] }
    return ''
}

function Test-EmptyValue {
    param([string]$Value)
    return [string]::IsNullOrWhiteSpace($Value)
}

function Invoke-RestJson {
    param(
        [Parameter(Mandatory = $true)][string]$Uri,
        [string]$Method = 'GET',
        [hashtable]$Headers = @{},
        $Body = $null,
        [int]$TimeoutSec = 30
    )

    $params = @{
        Uri             = $Uri
        Method          = $Method
        Headers         = $Headers
        UseBasicParsing = $true
        TimeoutSec      = $TimeoutSec
    }

    if ($null -ne $Body) {
        $json = if ($Body -is [string]) { $Body } else { $Body | ConvertTo-Json -Depth 8 -Compress }
        $params['Body'] = [System.Text.Encoding]::UTF8.GetBytes($json)
        $params['ContentType'] = 'application/json; charset=utf-8'
    }

    try {
        $response = Invoke-WebRequest @params
    } catch {
        $status = 0
        $message = $_.Exception.Message

        if ($null -ne $_.Exception.PSObject.Properties['Response'] -and $null -ne $_.Exception.Response) {
            try { $status = [int]$_.Exception.Response.StatusCode } catch { }
            try {
                $stream = $_.Exception.Response.GetResponseStream()
                $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
                $rawBody = $reader.ReadToEnd()
                $reader.Close()

                if (-not [string]::IsNullOrWhiteSpace($rawBody)) {
                    try {
                        $err = $rawBody | ConvertFrom-Json
                        if ($null -ne $err.PSObject.Properties['error']) {
                            $message = [string]$err.error
                        } elseif ($null -ne $err.PSObject.Properties['message']) {
                            $message = [string]$err.message
                        } else {
                            $message = $rawBody
                        }
                    } catch {
                        $message = $rawBody
                    }
                }
            } catch { }
        }

        throw ("HTTP {0}: {1}" -f $status, $message)
    }

    $bytes = $response.RawContentStream.ToArray()
    if ($null -eq $bytes -or $bytes.Length -eq 0) { return $null }

    $text = [System.Text.Encoding]::UTF8.GetString($bytes)
    if ([string]::IsNullOrWhiteSpace($text)) { return $null }

    return ($text | ConvertFrom-Json)
}

function Get-ApiStatusCode {
    param([string]$Message)

    if ($Message -match '^HTTP (\d+):') { return [int]$Matches[1] }
    return 0
}

function Write-JournalEntry {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [string]$Task,
        [string]$Action,
        [string]$Reason
    )

    $clean = { param([string]$s) if ($null -eq $s) { return '' } return ($s -replace '\|', '/') }
    $line = "| {0} | {1} | {2} | {3} |" -f (Get-Date -Format 'yyyy-MM-dd'), (& $clean $Task), (& $clean $Action), (& $clean $Reason)
    Add-Content -LiteralPath $Path -Value $line -Encoding UTF8
}
