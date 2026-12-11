<#
Plays a guest through the API against the dev server and prints every status code and body.

    .\tools\smoke_game.ps1                       # daily + stage 1, ends by giving up
    .\tools\smoke_game.ps1 -Target ocean         # ends by winning stage 1 (pass its target word)
    .\tools\smoke_game.ps1 -Guess river          # use another dictionary word for the first guess

Words must be in the imported 50k dictionary: the dev container has no embedder yet, so an
uncached word returns embedding_unavailable.
#>
param(
  [string]$Target = "",
  [string]$Guess = "water"
)

$base = "http://localhost:8000/api/v1"
$health = curl.exe -s -o NUL -w "%{http_code}" "$base/health/"
if ($health -ne "200") {
  Write-Host "Backend is not reachable (health returned '$health'). Start it: cd vajeh-infra; .\dev.ps1 dev" -ForegroundColor Red
  return
}

$jar = "$env:TEMP\vj.txt"
Remove-Item $jar -ErrorAction SilentlyContinue
curl.exe -s -c $jar -b $jar "$base/auth/csrf/" -o NUL
$token = ((Select-String -Path $jar -Pattern "csrftoken").Line -split "\s+")[-1]
if (-not $token) {
  Write-Host "No CSRF token: GET $base/auth/csrf/ did not set the csrftoken cookie." -ForegroundColor Red
  return
}

function Call($method, $path, $json) {
  $curlArgs = @("-s", "-c", $jar, "-b", $jar, "-X", $method, "-H", "X-CSRFToken: $token",
                "-w", "`n[HTTP %{http_code}]")
  if ($json) {
    Set-Content "$env:TEMP\vj-body.json" $json -NoNewline
    $curlArgs += @("-H", "Content-Type: application/json", "--data-binary", "@$env:TEMP\vj-body.json")
  }
  Write-Host ">> $method $path $json" -ForegroundColor Cyan
  $text = (curl.exe @curlArgs "$base$path") -join "`n"
  Write-Host $text
  return $text
}
function JsonOf($text) { ($text -split "`n\[HTTP")[0] | ConvertFrom-Json }

Call POST "/players/bootstrap/" "{}" | Out-Null
Call GET "/config/" | Out-Null
Call GET "/stages/progress/" | Out-Null

# --- the daily challenge (404 daily_unavailable if you approved none) ---
Call GET "/daily/today/" | Out-Null
Call POST "/game/sessions/" '{"mode":"daily"}' | Out-Null

# --- stage 1 ---
$created = Call POST "/game/sessions/" '{"mode":"stage","stage_number":1}'
$id = (JsonOf $created).id
if (-not $id) { Write-Host "No session was created: see the response above." -ForegroundColor Red; return }
Write-Host "session id: $id" -ForegroundColor Yellow

Call POST "/game/sessions/$id/guesses/" "{`"word`":`"$Guess`"}" | Out-Null
Call POST "/game/sessions/$id/guesses/" "{`"word`":`"$($Guess.ToUpper())`"}" | Out-Null   # duplicate
Call POST "/game/sessions/$id/guesses/" '{"word":"zzzzqx"}' | Out-Null                    # 422 not found
Call POST "/game/sessions/$id/guesses/" '{"word":"two words"}' | Out-Null                 # 422 format
Call POST "/game/sessions/$id/hint/" | Out-Null
Call POST "/game/sessions/$id/hint/" | Out-Null
Call GET "/game/sessions/$id/" | Out-Null                                                 # no target_word yet

if ($Target) {
  Call POST "/game/sessions/$id/guesses/" "{`"word`":`"$Target`"}" | Out-Null             # the win + result
} else {
  Call POST "/game/sessions/$id/give-up/" | Out-Null
}
Call GET "/game/sessions/$id/result/" | Out-Null
Call POST "/game/sessions/$id/guesses/" "{`"word`":`"$Guess`"}" | Out-Null                # 409 session_finished

# --- the rules around it ---
Call POST "/game/sessions/" '{"mode":"stage","stage_number":2}' | Out-Null                # 200 after a win, else 403 stage_locked
Call POST "/game/sessions/" '{"mode":"stage","stage_number":4}' | Out-Null                # 403 login_required (or 404 if you have fewer stages)
Call POST "/analytics/events/" '{"events":[{"name":"share_click","props":{"from":"smoke"}}]}' | Out-Null   # 204
Call POST "/analytics/events/" '{"events":[{"name":"level_up"}]}' | Out-Null              # 400: server-only name
Call GET "/players/me/" | Out-Null