"""Freedom Music 1.0.0. GPL-3.0. Apply once on a fresh checkout of both integration branches."""
from pathlib import Path
import re, shutil
src=Path("echo-src/innertube/src/main/kotlin/com/music/innertube")
root=Path("core/innertube/src/main/kotlin")
dest=root/"com/music/innertube"
dest.mkdir(parents=True)
shutil.copytree(src/"models/body",dest/"models/body")
for name in ["YouTubeClient","YouTubeLocale","Context"]:
    shutil.copy(src/f"models/{name}.kt",dest/"models")
# Reuse Echo's HTTP engine across independent request contexts. Do not share cookies between requests.
e=(src/"InnerTube.kt").read_text().split("  private suspend fun returnYouTubeDislike")[0]+"\n}\n"
e=re.sub(r'^import .*(?:ApiText|MediaInfo|ReturnYouTubeDislikeResponse|NextResponse|utils\.sha1|utils\.parseCookieString)$','',e,flags=re.M)
e=re.sub(r'  var ipVersion:.*','',e)
e=e.replace("private var httpClient = createClient()",'''private val httpClient get() = shared
  private companion object {
    val shared by lazy { InnerTube().createClient() }
  }
  private fun parseCookieString(raw: String) = raw.split(';').filter { '=' in it }
    .associate { it.substringBefore('=').trim() to it.substringAfter('=').trim() }
  private fun sha1(raw: String) = java.security.MessageDigest.getInstance("SHA-1")
    .digest(raw.toByteArray()).joinToString("") { "%02x".format(it) }''')
e=e[:e.index('  var proxy:')]+e[e.index('  var useLoginForBrowse'):]
e=e[:e.index('          // Cache configuration')]+e[e.index('        }\n      }\n\n      // Request timeout'):]
e=e.replace('        header("Accept-Language", "\u0024{locale.hl},\u0024{locale.gl};q=0.9,en;q=0.8")','').replace('    contentType(ContentType.Application.Json)','    header("Accept-Language", locale.hl)\n    contentType(ContentType.Application.Json)')
assert e.count('{')==e.count('}')
(dest/"InnerTube.kt").write_text(e)
facade=root/"re/muwmix/yuma/innertube/InnerTube.kt"
y=facade.read_text()
adapter="""
    // Echo Music transport, with an isolated account snapshot for every request.
    private fun echo(state: PlaybackAuthState = currentAuthState(), region: YouTubeLocale = locale, login: Boolean = true) =
        com.music.innertube.InnerTube().also {
            it.locale = com.music.innertube.models.YouTubeLocale(region.gl, region.hl)
            it.visitorData = state.visitorData
            it.cookie = if (login) state.cookie else null
            it.dataSyncId = if (login) state.dataSyncId else null
            it.useLoginForBrowse = login && useLoginForBrowse
        }

    private fun YouTubeClient.asEcho() = com.music.innertube.models.YouTubeClient(
        clientName, clientVersion, clientId, userAgent, osName, osVersion, deviceMake,
        deviceModel, androidSdkVersion, buildId, cronetVersion, packageName, friendlyName,
        loginSupported, loginRequired, useSignatureTimestamp, isEmbedded, useWebPoTokens
    )
"""
y=y.replace('    // Browse / Search / Queue',adapter)
for method,call in {
    'search':'echo(region = localeOverride ?: locale, login = useAccountContext).search(client.asEcho(), query, params, continuation, if (useAccountContext) null else false)',
    'browse':'echo().browse(client.asEcho(), browseId, params, continuation, setLogin)',
    'next':'echo().next(client.asEcho(), videoId, playlistId, playlistSetVideoId, index, params, continuation)'
}.items():
    i=y.index('        ensureVisitorData()',y.index('    suspend fun '+method+'('))
    y=y[:i]+'        ensureVisitorData()\n        return '+call+y[y.index('\n    }',i):]
y=re.sub(r'playback.player\(\n.*?\n    \)','echo(authState, login = setLogin).player(client.asEcho(), videoId, playlistId, signatureTimestamp, poToken)',y,flags=re.S)
y=re.sub(r'playback.registerPlayback\(\n.*?\n    \)','echo(authState).registerPlayback(url, cpn, playlistId, client.asEcho())',y,flags=re.S)
y=y.replace('browseDelegate.getSwJsData()', 'echo().getSwJsData()')
for name in ('getSearchSuggestions getQueue getTranscript accountMenu likeVideo unlikeVideo subscribeChannel unsubscribeChannel likePlaylist unlikePlaylist addToPlaylist addPlaylistToPlaylist removeFromPlaylist moveSongPlaylist renamePlaylist deletePlaylist').split():
    y,n=re.subn(r'(browseDelegate|library|account)\.'+name+r'\(client(.*?), currentAuthState\(\), locale\)',r'echo().'+name+r'(client.asEcho()\2)',y)
    assert n==1,name
facade.write_text(y)
app=Path('app/build.gradle.kts')
a=app.read_text().replace('applicationId = "re.muwmix.yumaplayer"','applicationId = "in.freedom.music.player"').replace('applicationIdSuffix = ".debug"','').replace('versionName = "1.2.0-RC.4"','versionName = "1.0.0"')
a=re.sub(r'^.*debugImplementation\(libs.leakcanary.android\).*$', '', a,flags=re.M)
app.write_text(a)
for file in Path('app/src').glob('*/res/values*/*.xml'):
    s=file.read_text()
    t=re.sub(r'(<string name="app_name(?:_debug|_canary)?"[^>]*>).*?</string>',r'\1Freedom Music</string>',s)
    if t!=s:file.write_text(t)
print("Freedom Music: Echo transport linked")

with (dest/"InnerTube.kt").open("a") as f:
    f.write("\n@kotlinx.serialization.Serializable\nprivate data class PlaylistDeleteBody(val context: Context, val playlistId: String)\n")
app.write_text(a.replace('"@string/app_name"', '"Freedom Music"'))
for base in ('designsystem','core'):
    for file in Path(base).glob('src/main/res/values*/*.xml'):
        s=file.read_text()
        t=re.sub(r'(<string name="app_name"[^>]*>).*?</string>',r'\1Freedom Music</string>',s)
        if t!=s:file.write_text(t)
# Keep the streaming route on Echo, including metered and cached playback plans.
policy=Path('app/src/main/kotlin/re/muwmix/yuma/playback/resolvers/PlaybackSourcePolicy.kt')
s=policy.read_text()
s=s[:s.index('    val effective =')]+'    val effective = PlaybackSource.YT_MUSIC\n'+s[s.index('    val isSongCachingActive'):]
policy.write_text(s)
