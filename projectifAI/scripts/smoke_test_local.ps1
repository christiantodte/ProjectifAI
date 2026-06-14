param(
    [string]$BaseUrl = "http://127.0.0.1:8787"
)

$ErrorActionPreference = "Stop"
$body = @{
    paths = @("samples/project_docs")
    now = "2026-06-08T12:00:00+00:00"
    projectName = "Sample Migration Project"
    peopleSkills = "samples/people_skills.json"
} | ConvertTo-Json -Compress

$health = Invoke-RestMethod -Method Get "$BaseUrl/health"
$plan = Invoke-RestMethod -Method Post "$BaseUrl/plan" -ContentType "application/json" -Body $body

[pscustomobject]@{
    healthOk = $health.ok
    findings = $plan.summary.finding_count
    highRisk = $plan.summary.risk_counts.high
    workItems = $plan.devops_structure.work_item_count
} | ConvertTo-Json -Compress

