#requires -Version 5.1
<#
.SYNOPSIS
    Локальная сводка по задачам Todoist (без Telegram и календарей).

.DESCRIPTION
    Собирает просроченные, сегодняшние и ожидающие задачи, пишет отчёт
    в reports\YYYY-MM-DD-morning.md или -evening.md. Существующий отчёт
    не перезаписывается: создаётся файл с суффиксом -2, -3 и т.д.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\digest.ps1

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\digest.ps1 -Kind evening

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\digest.ps1 -NoWrite
#>
param(
    [ValidateSet('morning', 'evening')]
    [string]$Kind = 'morning',

    [string]$Date = '',

    [switch]$Force,
    [switch]$NoWrite,
    [string]$EnvFile = '',
    [string]$ReportsDir = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'lib\common.ps1')
. (Join-Path $PSScriptRoot 'lib\todoist.ps1')

Set-Utf8Console

if ([string]::IsNullOrWhiteSpace($EnvFile)) {
    $EnvFile = Join-Path $PSScriptRoot '..\conf.env'
}

$day = (Get-Date).Date
if (-not [string]::IsNullOrWhiteSpace($Date)) {
    $parsed = [DateTime]::MinValue
    if (-not [DateTime]::TryParseExact($Date, 'yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$parsed)) {
        Write-Host 'ОШИБКА: -Date должен быть в формате YYYY-MM-DD.' -ForegroundColor Red
        exit 1
    }
    $day = $parsed.Date
}
$dateText = $day.ToString('yyyy-MM-dd')

$conf = $null
try {
    $conf = Read-ConfFile -Path $EnvFile
} catch {
    Write-Host ('ОШИБКА: ' + $_.Exception.Message) -ForegroundColor Red
    exit 2
}

$token = Get-ConfValue $conf 'TODOIST_API_TOKEN'
if (Test-EmptyValue $token) {
    Write-Host 'ОШИБКА: TODOIST_API_TOKEN не задан в conf.env.' -ForegroundColor Red
    exit 2
}

$tzName = Get-ConfValue $conf 'TZ'
if ([string]::IsNullOrWhiteSpace($tzName)) { $tzName = 'локальный' }

function Get-ProjectName {
    param($Task, $ProjectNames)
    if ($null -eq $Task) { return '' }
    $projectId = [string]$Task.project_id
    if ($ProjectNames.ContainsKey($projectId)) { return [string]$ProjectNames[$projectId] }
    return $projectId
}

function Get-TaskLabels {
    param($Task)
    if ($null -eq $Task) { return @() }
    if ($null -eq $Task.PSObject.Properties['labels']) { return @() }
    return ,@($Task.labels)
}

function Test-Waiting {
    param($Task)
    $labels = Get-TaskLabels $Task
    return (@($labels | Where-Object { ([string]$_).ToLowerInvariant() -eq 'waiting' }).Count -gt 0)
}

function Format-ReportTask {
    param($Task, $ProjectNames)
    $due = Get-TodoistDueDate $Task
    if ([string]::IsNullOrWhiteSpace($due)) { $due = 'без срока' }
    $priority = Get-TodoistPriorityLabel ([int]$Task.priority)
    $project = Get-ProjectName $Task $ProjectNames
    $labels = Get-TaskLabels $Task
    $line = '- `{0}` {1} · {2} · {3}' -f $priority, $due, $project, ([string]$Task.content)
    if ($labels.Count -gt 0) {
        $line += ' · #' + (($labels | ForEach-Object { [string]$_ }) -join ' #')
    }
    $line += ' · id=`' + [string]$Task.id + '`'
    return $line
}

function Add-TaskSection {
    param(
        [System.Collections.ArrayList]$Lines,
        [string]$Title,
        $Tasks,
        $ProjectNames
    )

    [void]$Lines.Add('### ' + $Title)
    [void]$Lines.Add('')
    if (@($Tasks).Count -eq 0) {
        [void]$Lines.Add('Нет задач.')
    } else {
        foreach ($task in @($Tasks)) {
            [void]$Lines.Add((Format-ReportTask $task $ProjectNames))
        }
    }
    [void]$Lines.Add('')
}

try {
    $tasks = @(Get-TodoistTasks -Token $token)
    $projects = @(Get-TodoistProjects -Token $token)
} catch {
    Write-Host ('ОШИБКА Todoist: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}

$projectMap = @{}
foreach ($project in $projects) {
    if ($null -eq $project) { continue }
    $projectMap[[string]$project.id] = [string]$project.name
}

$todayText = $day.ToString('yyyy-MM-dd')
$overdue = New-Object System.Collections.ArrayList
$today = New-Object System.Collections.ArrayList
$waiting = New-Object System.Collections.ArrayList

foreach ($task in $tasks) {
    if ($null -eq $task) { continue }
    $due = Get-TodoistDueDate $task
    if ($due -ne '' -and $due -lt $todayText) { [void]$overdue.Add($task) }
    if ($due -eq $todayText) { [void]$today.Add($task) }
    if (Test-Waiting $task) { [void]$waiting.Add($task) }
}

$sortScript = {
    param($Items)
    return @($Items | Sort-Object `
        @{ Expression = { $d = Get-TodoistDueDate $_; if ([string]::IsNullOrWhiteSpace($d)) { '9999-99-99' } else { $d } }; Ascending = $true }, `
        @{ Expression = { [int]$_.priority }; Descending = $true })
}
$overdue = @(& $sortScript $overdue)
$today = @(& $sortScript $today)
$waiting = @(& $sortScript $waiting)

$kindTitle = if ($Kind -eq 'morning') { 'утро' } else { 'вечер' }
$now = Get-Date

$completed = @()
$completedError = ''
if ($Kind -eq 'evening') {
    try {
        $until = [DateTimeOffset]::new($now.Year, $now.Month, $now.Day, $now.Hour, $now.Minute, $now.Second, [DateTimeOffset]::Now.Offset)
        $since = [DateTimeOffset]::new($day.Year, $day.Month, $day.Day, 0, 0, 0, $until.Offset)
        $completed = @(Get-TodoistCompleted -Token $token -Since $since -Until $until)
    } catch {
        $completedError = $_.Exception.Message
    }
}

$lines = New-Object System.Collections.ArrayList
[void]$lines.Add('# Сводка — ' + $dateText + ' (' + $kindTitle + ')')
[void]$lines.Add('')
[void]$lines.Add(('Сформировано: {0} · часовой пояс: {1}' -f $now.ToString('yyyy-MM-dd HH:mm'), $tzName))
[void]$lines.Add(('Источник: Todoist · активных задач: {0} · проектов: {1}' -f $tasks.Count, $projects.Count))
[void]$lines.Add('')
[void]$lines.Add('## Календарь')
[void]$lines.Add('')
[void]$lines.Add('Не подключён: Google Calendar и Яндекс-Календарь не настроены. События не собраны — раздел не означает, что день свободен.')
[void]$lines.Add('')
[void]$lines.Add('## Задачи')
[void]$lines.Add('')
Add-TaskSection -Lines $lines -Title ('Просрочено (' + $overdue.Count + ')') -Tasks $overdue -ProjectNames $projectMap
Add-TaskSection -Lines $lines -Title ('На сегодня (' + $today.Count + ')') -Tasks $today -ProjectNames $projectMap
Add-TaskSection -Lines $lines -Title ('Ожидает (`waiting`) (' + $waiting.Count + ')') -Tasks $waiting -ProjectNames $projectMap

if ($Kind -eq 'evening') {
    [void]$lines.Add('## Итоги дня')
    [void]$lines.Add('')
    if (-not [string]::IsNullOrWhiteSpace($completedError)) {
        [void]$lines.Add('Не удалось получить закрытые задачи: ' + $completedError)
    } elseif (@($completed).Count -eq 0) {
        [void]$lines.Add('Закрытых задач нет.')
    } else {
        [void]$lines.Add(('Закрыто сегодня: {0}' -f @($completed).Count))
        [void]$lines.Add('')
        foreach ($task in @($completed)) {
            $when = ''
            if ($null -ne $task.PSObject.Properties['completed_at']) { $when = [string]$task.completed_at }
            $project = Get-ProjectName $task $projectMap
            [void]$lines.Add(('- [x] {0} · {1} · {2}' -f [string]$task.content, $project, $when))
        }
    }
    [void]$lines.Add('')
}

[void]$lines.Add('## Почта → кандидаты в задачи')
[void]$lines.Add('')
[void]$lines.Add('Не подключена: Gmail API и Яндекс.IMAP в этом запуске не использовались.')
[void]$lines.Add('')
[void]$lines.Add('## Требует подтверждения')
[void]$lines.Add('')

$confirmCount = 0
if ($overdue.Count -gt 0) {
    [void]$lines.Add(('- [ ] Разобрать просроченные задачи: {0} (перенести или закрыть)' -f $overdue.Count))
    $confirmCount++
}
if ($today.Count -gt 0) {
    [void]$lines.Add(('- [ ] Подтвердить план на сегодня: {0} задач' -f $today.Count))
    $confirmCount++
}
if ($waiting.Count -gt 0) {
    [void]$lines.Add(('- [ ] Проверить ожидающие задачи: {0}' -f $waiting.Count))
    $confirmCount++
}
if ($confirmCount -eq 0) {
    [void]$lines.Add('- [ ] Нет действий')
}
[void]$lines.Add('')
[void]$lines.Add('## Заметки')
[void]$lines.Add('')
[void]$lines.Add('- Сводка создана локально, в Telegram не отправлялась.')
[void]$lines.Add('- Календарь и почта появятся после настройки Google/Яндекс.')
[void]$lines.Add('')

$markdown = ($lines -join "`r`n") + "`r`n"

if ($NoWrite) {
    Write-Output $markdown
    exit 0
}

if ([string]::IsNullOrWhiteSpace($ReportsDir)) {
    $ReportsDir = Join-Path $PSScriptRoot '..\reports'
}
if (-not (Test-Path -LiteralPath $ReportsDir)) {
    New-Item -ItemType Directory -Path $ReportsDir | Out-Null
}

$baseName = $dateText + '-' + $Kind
$reportPath = Join-Path $ReportsDir ($baseName + '.md')
if ((Test-Path -LiteralPath $reportPath) -and -not $Force) {
    $index = 2
    while (Test-Path -LiteralPath (Join-Path $ReportsDir ($baseName + '-' + $index + '.md'))) {
        $index++
    }
    $reportPath = Join-Path $ReportsDir ($baseName + '-' + $index + '.md')
}

[System.IO.File]::WriteAllText($reportPath, $markdown, (New-Object System.Text.UTF8Encoding($false)))

Write-Host ('Отчёт: ' + (Resolve-Path -LiteralPath $reportPath).Path) -ForegroundColor Green
Write-Host ('Задачи: просрочено — {0}, сегодня — {1}, waiting — {2}, всего активных — {3}' -f $overdue.Count, $today.Count, $waiting.Count, $tasks.Count)

exit 0
