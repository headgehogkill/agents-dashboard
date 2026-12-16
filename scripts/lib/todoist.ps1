# Todoist API v1: чтение и запись задач.
# Требует common.ps1 (Invoke-RestJson).

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$script:TodoistBase = 'https://api.todoist.com/api/v1'

function Get-TodoistHeaders {
    param([Parameter(Mandatory = $true)][string]$Token)
    return @{ Authorization = "Bearer $Token" }
}

function Invoke-TodoistApi {
    param(
        [Parameter(Mandatory = $true)][string]$Token,
        [Parameter(Mandatory = $true)][string]$Path,
        [string]$Method = 'GET',
        $Body = $null,
        [int]$TimeoutSec = 30
    )

    return Invoke-RestJson -Uri ($script:TodoistBase + $Path) -Method $Method -Headers (Get-TodoistHeaders $Token) -Body $Body -TimeoutSec $TimeoutSec
}

function Get-TodoistPaged {
    param(
        [Parameter(Mandatory = $true)][string]$Token,
        [Parameter(Mandatory = $true)][string]$Path,
        [string]$Collection = 'results',
        [int]$PageSize = 200
    )

    $items = New-Object System.Collections.ArrayList
    $cursor = $null

    do {
        $query = @('limit=' + $PageSize)
        if (-not [string]::IsNullOrWhiteSpace($cursor)) {
            $query += 'cursor=' + [uri]::EscapeDataString([string]$cursor)
        }
        $sep = if ($Path.Contains('?')) { '&' } else { '?' }
        $url = $Path + $sep + ($query -join '&')

        $page = Invoke-TodoistApi -Token $Token -Path $url
        if ($null -eq $page) { break }

        $bucket = $null
        if ($null -ne $page.PSObject.Properties[$Collection]) {
            $bucket = $page.$Collection
        } elseif ($null -ne $page.PSObject.Properties['results']) {
            $bucket = $page.results
        } elseif ($null -ne $page.PSObject.Properties['items']) {
            $bucket = $page.items
        }

        foreach ($item in @($bucket)) {
            if ($null -ne $item) { [void]$items.Add($item) }
        }

        $cursor = $null
        if ($null -ne $page.PSObject.Properties['next_cursor']) {
            $cursor = $page.next_cursor
        }
    } while (-not [string]::IsNullOrWhiteSpace([string]$cursor))

    return $items
}

function Get-TodoistTasks {
    param(
        [Parameter(Mandatory = $true)][string]$Token,
        [string]$ProjectId = ''
    )

    $path = '/tasks'
    if (-not [string]::IsNullOrWhiteSpace($ProjectId)) {
        $path += '?project_id=' + [uri]::EscapeDataString($ProjectId)
    }
    return Get-TodoistPaged -Token $Token -Path $path -Collection 'results'
}

function Get-TodoistProjects {
    param([Parameter(Mandatory = $true)][string]$Token)
    return Get-TodoistPaged -Token $Token -Path '/projects' -Collection 'results'
}

function Get-TodoistCompleted {
    param(
        [Parameter(Mandatory = $true)][string]$Token,
        [Parameter(Mandatory = $true)][datetimeoffset]$Since,
        [Parameter(Mandatory = $true)][datetimeoffset]$Until
    )

    $query = @(
        'since=' + [uri]::EscapeDataString($Since.ToString('yyyy-MM-ddTHH:mm:sszzz'))
        'until=' + [uri]::EscapeDataString($Until.ToString('yyyy-MM-ddTHH:mm:sszzz'))
    )
    return Get-TodoistPaged -Token $Token -Path ('/tasks/completed/by_completion_date?' + ($query -join '&')) -Collection 'items' -PageSize 50
}

function Get-TodoistDueDate {
    param($Task)

    if ($null -eq $Task) { return '' }
    if ($null -eq $Task.PSObject.Properties['due']) { return '' }

    $due = $Task.due
    if ($null -eq $due) { return '' }
    if ($null -eq $due.PSObject.Properties['date']) { return '' }

    $value = [string]$due.date
    if ($value.Length -ge 10) { return $value.Substring(0, 10) }
    return $value
}

function Get-TodoistPriorityLabel {
    param([int]$Priority)

    switch ($Priority) {
        4 { return 'p1' }
        3 { return 'p2' }
        2 { return 'p3' }
        1 { return 'p4' }
        default { return 'p3' }
    }
}

function ConvertTo-NormalizedText {
    param([string]$Text)

    if ([string]::IsNullOrWhiteSpace($Text)) { return '' }
    $value = $Text.ToLowerInvariant()
    $value = [regex]::Replace($value, '[^\p{L}\p{N}]+', ' ')
    return $value.Trim()
}

function Find-TodoistDuplicate {
    param(
        $Tasks,
        [string]$Content,
        [string]$SourceId = '',
        [int]$WindowDays = 7
    )

    $normalized = ConvertTo-NormalizedText $Content
    $cutoff = [DateTime]::UtcNow.AddDays(-1 * $WindowDays)

    foreach ($task in @($Tasks)) {
        if ($null -eq $task) { continue }

        if ($null -ne $task.PSObject.Properties['added_at'] -and -not [string]::IsNullOrWhiteSpace([string]$task.added_at)) {
            $added = [DateTime]::MinValue
            if ([DateTime]::TryParse([string]$task.added_at, [ref]$added)) {
                if ($added.ToUniversalTime() -lt $cutoff) { continue }
            }
        }

        if ((ConvertTo-NormalizedText ([string]$task.content)) -eq $normalized) {
            return $task
        }

        if (-not [string]::IsNullOrWhiteSpace($SourceId)) {
            $description = ''
            if ($null -ne $task.PSObject.Properties['description']) {
                $description = [string]$task.description
            }
            if ($description.IndexOf($SourceId, [StringComparison]::OrdinalIgnoreCase) -ge 0) {
                return $task
            }
        }
    }

    return $null
}

function Get-TodoistTaskUrl {
    param([string]$TaskId)
    if ([string]::IsNullOrWhiteSpace($TaskId)) { return '' }
    return "https://app.todoist.com/app/task/$TaskId"
}

function New-TodoistProject {
    param(
        [Parameter(Mandatory = $true)][string]$Token,
        [Parameter(Mandatory = $true)][string]$Name
    )

    $body = @{ name = $Name }
    return Invoke-TodoistApi -Token $Token -Path '/projects' -Method 'POST' -Body $body
}

function New-TodoistTask {
    param(
        [Parameter(Mandatory = $true)][string]$Token,
        [Parameter(Mandatory = $true)][string]$Content,
        [string]$Description = '',
        [string]$ProjectId = '',
        [int]$Priority = 0,
        [string[]]$Labels = @(),
        [string]$Due = '',
        [string]$ParentId = ''
    )

    $body = @{ content = $Content }
    if (-not [string]::IsNullOrWhiteSpace($Description)) { $body['description'] = $Description }
    if (-not [string]::IsNullOrWhiteSpace($ProjectId)) { $body['project_id'] = $ProjectId }
    if (-not [string]::IsNullOrWhiteSpace($ParentId)) { $body['parent_id'] = $ParentId }
    if ($Priority -ge 1 -and $Priority -le 4) { $body['priority'] = $Priority }
    if ($null -ne $Labels -and $Labels.Count -gt 0) { $body['labels'] = @($Labels) }

    if (-not [string]::IsNullOrWhiteSpace($Due)) {
        if ($Due -match '^\d{4}-\d{2}-\d{2}$') {
            $body['due_date'] = $Due
        } else {
            $body['due_string'] = $Due
        }
    }

    return Invoke-TodoistApi -Token $Token -Path '/tasks' -Method 'POST' -Body $body
}

function Update-TodoistTask {
    param(
        [Parameter(Mandatory = $true)][string]$Token,
        [Parameter(Mandatory = $true)][string]$TaskId,
        [string]$Due = ''
    )

    $body = @{}
    if (-not [string]::IsNullOrWhiteSpace($Due)) {
        if ($Due -match '^\d{4}-\d{2}-\d{2}$') {
            $body['due_date'] = $Due
        } else {
            $body['due_string'] = $Due
        }
    }

    return Invoke-TodoistApi -Token $Token -Path ('/tasks/' + [uri]::EscapeDataString($TaskId)) -Method 'POST' -Body $body
}

function Close-TodoistTask {
    param(
        [Parameter(Mandatory = $true)][string]$Token,
        [Parameter(Mandatory = $true)][string]$TaskId
    )

    return Invoke-TodoistApi -Token $Token -Path ('/tasks/' + [uri]::EscapeDataString($TaskId) + '/close') -Method 'POST'
}
