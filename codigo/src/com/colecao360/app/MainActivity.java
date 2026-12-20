package com.colecao360.app;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.media.MediaScannerConnection;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.view.View;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private WebView webView;
    private ValueCallback<Uri[]> fileCallback;
    private final ExecutorService pool = Executors.newFixedThreadPool(4);
    private static final int FILE_REQUEST = 1001;
    private static final int CREATE_DOC_REQUEST = 1002;
    private static final String UA = "Colecao360/1.5.1 (Android)";
    private static final long COVER_CACHE_MAX = 250L * 1024 * 1024;

    // Salvamento no Android 9 via seletor de arquivo (sem permissao de armazenamento)
    private File pendingSaveTemp;
    private String pendingSaveCallback;
    private String pendingSaveName;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        webView = new WebView(this);
        webView.setBackgroundColor(0xFF101418);
        setContentView(webView);

        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);

        webView.addJavascriptInterface(new Bridge(), "AndroidBridge");
        webView.setWebViewClient(new WebViewClient() {
            /**
             * Cache persistente de capas/artes: imagens do XboxUnity e da
             * x360db sao guardadas no aparelho na primeira vez e servidas
             * do disco depois (funciona offline e abre mais rapido).
             */
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view,
                                                              WebResourceRequest request) {
                try {
                    if (request == null || !"GET".equals(request.getMethod())) return null;
                    String url = request.getUrl() == null ? "" : request.getUrl().toString();
                    if (!isCacheableArtUrl(url)) return null;
                    String clean = stripRetryParam(url);
                    File cached = coverCacheFile(clean);
                    String mime = artMime(clean);
                    if (cached.exists() && cached.length() > 0) {
                        return new WebResourceResponse(mime, null,
                                new FileInputStream(cached));
                    }
                    byte[] bytes = downloadBytes(clean, 8 * 1024 * 1024);
                    if (bytes == null || bytes.length == 0) return null;
                    writeFile(cached, bytes);
                    pruneCoverCache();
                    return new WebResourceResponse(mime, null,
                            new ByteArrayInputStream(bytes));
                } catch (Exception e) {
                    return null;
                }
            }
        });
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                Intent intent = params.createIntent();
                try {
                    startActivityForResult(intent, FILE_REQUEST);
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState);
        } else {
            webView.loadUrl("file:///android_asset/index.html");
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == FILE_REQUEST && fileCallback != null) {
            Uri[] result = null;
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                result = new Uri[]{data.getData()};
            }
            fileCallback.onReceiveValue(result);
            fileCallback = null;
        }
        if (requestCode == CREATE_DOC_REQUEST) {
            final String cb = pendingSaveCallback;
            final File temp = pendingSaveTemp;
            final String name = pendingSaveName;
            pendingSaveCallback = null;
            pendingSaveTemp = null;
            pendingSaveName = null;
            if (resultCode == RESULT_OK && data != null && data.getData() != null
                    && temp != null && temp.exists()) {
                final Uri dest = data.getData();
                pool.execute(() -> {
                    boolean ok = false;
                    try (InputStream in = new FileInputStream(temp);
                         OutputStream out = getContentResolver().openOutputStream(dest)) {
                        if (out != null) {
                            byte[] buf = new byte[16384];
                            int n;
                            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                            ok = true;
                        }
                    } catch (Exception ignored) {
                    }
                    if (temp != null) temp.delete();
                    deliverSave(cb, ok,
                            ok ? "Salvo como " + name + " na pasta que você escolheu."
                               : "Não consegui salvar o arquivo.",
                            ok ? dest.toString() : "");
                });
            } else {
                if (temp != null) temp.delete();
                deliverSave(cb, false, "Salvamento cancelado.", "");
            }
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (webView != null) webView.saveState(outState);
    }

    @Override
    public void onBackPressed() {
        if (webView == null) { super.onBackPressed(); return; }
        webView.evaluateJavascript(
            "(window.__androidBack && window.__androidBack()) ? 'handled' : 'exit'",
            value -> {
                if (value == null || !value.contains("handled")) {
                    runOnUiThread(() -> finish());
                }
            });
    }

    @Override
    protected void onDestroy() {
        pool.shutdownNow();
        if (webView != null) {
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }

    /* ================= utilidades de rede/arquivo ================= */

    private static String safeCb(String callbackId) {
        return callbackId == null ? "" : callbackId.replaceAll("[^A-Za-z0-9]", "");
    }

    private static boolean isAllowedArtHost(String url) {
        if (url == null) return false;
        String u = url.toLowerCase(Locale.US);
        return u.startsWith("https://xboxunity.net/")
                || u.startsWith("https://assets.xboxunity.net/")
                || u.startsWith("https://xenia-manager.github.io/")
                || u.startsWith("https://download.xbox.com/")
                || u.startsWith("http://download.xbox.com/")
                || u.startsWith("https://raw.githubusercontent.com/");
    }

    private static boolean isCacheableArtUrl(String url) {
        if (url == null) return false;
        String u = url.toLowerCase(Locale.US);
        return (u.startsWith("https://assets.xboxunity.net/web/covers/"))
                || (u.startsWith("https://xboxunity.net/resources/lib/cover.php"))
                || (u.startsWith("https://xenia-manager.github.io/x360db/")
                    && u.contains("/artwork/"));
    }

    private static String stripRetryParam(String url) {
        return url.replaceAll("([?&])r=\\d+(&|$)", "$1").replaceAll("[?&]$", "");
    }

    private static String artMime(String url) {
        String u = url.toLowerCase(Locale.US);
        if (u.contains(".png")) return "image/png";
        if (u.contains(".webp")) return "image/webp";
        return "image/jpeg";
    }

    private File coverCacheDir() {
        File dir = new File(getFilesDir(), "cover-cache");
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    private File coverCacheFile(String url) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] digest = md.digest(url.getBytes(StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder();
        for (byte b : digest) sb.append(String.format(Locale.US, "%02x", b));
        return new File(coverCacheDir(), sb.toString() + ".img");
    }

    private void pruneCoverCache() {
        try {
            File[] files = coverCacheDir().listFiles();
            if (files == null) return;
            long total = 0;
            for (File f : files) total += f.length();
            if (total <= COVER_CACHE_MAX) return;
            Arrays.sort(files, (a, b) -> Long.compare(a.lastModified(), b.lastModified()));
            for (File f : files) {
                if (total <= COVER_CACHE_MAX) break;
                total -= f.length();
                f.delete();
            }
        } catch (Exception ignored) {
        }
    }

    private static void writeFile(File file, byte[] bytes) throws Exception {
        File parent = file.getParentFile();
        if (parent != null && !parent.exists()) parent.mkdirs();
        try (FileOutputStream out = new FileOutputStream(file)) {
            out.write(bytes);
        }
    }

    private static byte[] readAll(InputStream in, int maxBytes) throws Exception {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) {
            bos.write(buf, 0, n);
            if (bos.size() > maxBytes) return null;
        }
        return bos.toByteArray();
    }

    /**
     * Corrige redirects quebrados do XboxUnity: o Cover.php responde 301
     * para "http:/assets.xboxunity.net/..." (HTTP e barra faltando), que o
     * Android bloqueia. Normalizamos para a URL final em HTTPS.
     */
    private static String fixArtRedirect(String current, String location) {
        if (location == null) return null;
        String loc = location.trim();
        if (loc.startsWith("http:/") && !loc.startsWith("http://")) {
            loc = "https://" + loc.substring("http:/".length());
        } else if (loc.startsWith("http://assets.xboxunity.net/")
                || loc.startsWith("http://xboxunity.net/")
                || loc.startsWith("http://download.xbox.com/")) {
            loc = "https://" + loc.substring("http://".length());
        } else if (loc.startsWith("//")) {
            loc = "https:" + loc;
        } else if (loc.startsWith("/")) {
            try {
                URL base = new URL(current);
                loc = base.getProtocol() + "://" + base.getHost() + loc;
            } catch (Exception e) {
                return null;
            }
        }
        return loc;
    }

    /** Baixa bytes de uma URL de arte permitida. Null em qualquer falha. */
    private byte[] downloadBytes(String url, int maxBytes) {
        String target = url;
        if (target != null && target.startsWith("http://download.xbox.com/")) {
            target = "https://" + target.substring("http://".length());
        }
        // URL antiga do Cover.php: corrige ja de saida se der pra montar a final
        for (int hop = 0; hop < 5; hop++) {
            if (!isAllowedArtHost(target)) return null;
            HttpURLConnection conn = null;
            try {
                conn = (HttpURLConnection) new URL(target).openConnection();
                conn.setConnectTimeout(8000);
                conn.setReadTimeout(12000);
                conn.setRequestProperty("User-Agent", UA);
                conn.setInstanceFollowRedirects(false);
                int code = conn.getResponseCode();
                if (code == 301 || code == 302 || code == 303
                        || code == 307 || code == 308) {
                    String next = fixArtRedirect(target, conn.getHeaderField("Location"));
                    if (next == null) return null;
                    target = next;
                    continue;
                }
                if (code != 200) return null;
                String type = conn.getContentType();
                if (type != null && !type.startsWith("image/")
                        && !type.startsWith("application/octet-stream")) return null;
                try (InputStream in = conn.getInputStream()) {
                    return readAll(in, maxBytes);
                }
            } catch (Exception e) {
                return null;
            } finally {
                if (conn != null) conn.disconnect();
            }
        }
        return null;
    }

    private static String sanitizeFilename(String name, String fallback) {
        String n = name == null ? "" : name.trim();
        n = n.replaceAll("[\\\\/:*?\"<>|]", "-").replaceAll("\\s+", " ");
        if (n.length() > 90) n = n.substring(0, 90).trim();
        return n.isEmpty() ? fallback : n;
    }

    private void deliverSave(String cb, boolean ok, String message, String uri) {
        final String safe = safeCb(cb);
        runOnUiThread(() -> {
            if (webView == null) return;
            webView.evaluateJavascript(
                    "window.__saveResult && window.__saveResult('" + safe + "',"
                            + ok + "," + JSONObject.quote(message == null ? "" : message)
                            + "," + JSONObject.quote(uri == null ? "" : uri) + ")", null);
        });
    }

    /**
     * Salva bytes na galeria (imagens) ou em Downloads (zip).
     * Android 10+: MediaStore, sem permissao. Android 9: seletor de
     * arquivo do sistema (tambem sem permissao de armazenamento).
     */
    private void saveBytes(byte[] bytes, String filename, String mime,
                           boolean toDownloads, String callbackId) {
        final String name = sanitizeFilename(filename,
                toDownloads ? "colecao-360.zip" : "imagem.jpg");
        if (bytes == null || bytes.length == 0) {
            deliverSave(callbackId, false, "Não consegui baixar a imagem.", "");
            return;
        }
        if (Build.VERSION.SDK_INT >= 29) {
            pool.execute(() -> {
                Uri uri = null;
                boolean ok = false;
                try {
                    ContentValues values = new ContentValues();
                    values.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
                    values.put(MediaStore.MediaColumns.MIME_TYPE, mime);
                    values.put(MediaStore.MediaColumns.RELATIVE_PATH,
                            (toDownloads ? Environment.DIRECTORY_DOWNLOADS
                                         : Environment.DIRECTORY_PICTURES)
                                    + "/Colecao360");
                    values.put(MediaStore.MediaColumns.IS_PENDING, 1);
                    Uri collection = toDownloads
                            ? MediaStore.Downloads.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
                            : MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
                    uri = getContentResolver().insert(collection, values);
                    if (uri != null) {
                        try (OutputStream out = getContentResolver().openOutputStream(uri)) {
                            if (out != null) {
                                out.write(bytes);
                                ok = true;
                            }
                        }
                        ContentValues done = new ContentValues();
                        done.put(MediaStore.MediaColumns.IS_PENDING, 0);
                        getContentResolver().update(uri, done, null, null);
                    }
                } catch (Exception ignored) {
                    ok = false;
                }
                String where = toDownloads
                        ? "Salvo em Downloads/Colecao360/" + name
                        : "Salvo na galeria, álbum Colecao360 (" + name + ")";
                deliverSave(callbackId, ok,
                        ok ? where : "Não consegui salvar no aparelho.",
                        ok && uri != null ? uri.toString() : "");
            });
        } else {
            // Android 9: seletor de arquivo (SAF), sem permissao sensivel
            pool.execute(() -> {
                try {
                    File temp = new File(getCacheDir(), "save-" + System.currentTimeMillis());
                    writeFile(temp, bytes);
                    runOnUiThread(() -> {
                        pendingSaveTemp = temp;
                        pendingSaveCallback = callbackId;
                        pendingSaveName = name;
                        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                        intent.addCategory(Intent.CATEGORY_OPENABLE);
                        intent.setType(mime);
                        intent.putExtra(Intent.EXTRA_TITLE, name);
                        try {
                            startActivityForResult(intent, CREATE_DOC_REQUEST);
                        } catch (Exception e) {
                            pendingSaveTemp = null;
                            pendingSaveCallback = null;
                            temp.delete();
                            deliverSave(callbackId, false,
                                    "Não consegui abrir o seletor de arquivos.", "");
                        }
                    });
                } catch (Exception e) {
                    deliverSave(callbackId, false, "Não consegui salvar no aparelho.", "");
                }
            });
        }
    }

    private interface CoversCallback {
        void done(JSONArray covers);
    }

    public class Bridge {
        /** Compartilha texto (backup) pela folha nativa do Android. */
        @JavascriptInterface
        public void shareText(String title, String text) {
            runOnUiThread(() -> {
                Intent send = new Intent(Intent.ACTION_SEND);
                send.setType("text/plain");
                send.putExtra(Intent.EXTRA_SUBJECT, title);
                send.putExtra(Intent.EXTRA_TEXT, text);
                startActivity(Intent.createChooser(send, title));
            });
        }

        /** Compartilha um arquivo ja salvo (zip do pacote Aurora). */
        @JavascriptInterface
        public void shareFile(final String uriString, final String title) {
            if (uriString == null || !uriString.startsWith("content://")) return;
            runOnUiThread(() -> {
                try {
                    Intent send = new Intent(Intent.ACTION_SEND);
                    send.setType("application/zip");
                    send.putExtra(Intent.EXTRA_STREAM, Uri.parse(uriString));
                    send.putExtra(Intent.EXTRA_SUBJECT, title);
                    send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    startActivity(Intent.createChooser(send, title));
                } catch (Exception ignored) {
                }
            });
        }

        /**
         * Busca no XboxUnity a melhor capa (oficial e bem avaliada) de um TitleID
         * e devolve so o CoverID pro app montar a URL da imagem sob demanda.
         */
        @JavascriptInterface
        public void fetchCoverInfo(final String titleId, final String callbackId) {
            fetchCoverListInternal(titleId, covers -> {
                String best = "";
                int bestScore = -1;
                if (covers != null) {
                    for (int i = 0; i < covers.length(); i++) {
                        JSONObject c = covers.optJSONObject(i);
                        if (c == null) continue;
                        int score = ("1".equals(c.optString("Official")) ? 100 : 0)
                                + c.optInt("Rating", 0) * 10;
                        if (score > bestScore) {
                            bestScore = score;
                            best = c.optString("CoverID", "");
                        }
                    }
                }
                deliver(callbackId, best);
            });
        }

        /** Lista todas as capas alternativas de um TitleID no XboxUnity. */
        @JavascriptInterface
        public void fetchCoverList(final String titleId, final String callbackId) {
            fetchCoverListInternal(titleId, covers -> {
                JSONArray out = new JSONArray();
                if (covers != null) {
                    for (int i = 0; i < covers.length(); i++) {
                        JSONObject c = covers.optJSONObject(i);
                        if (c == null) continue;
                        String cid = c.optString("CoverID", "");
                        if (cid.isEmpty()) continue;
                        try {
                            JSONObject o = new JSONObject();
                            o.put("cid", cid);
                            o.put("official", "1".equals(c.optString("Official")));
                            o.put("rating", c.optInt("Rating", 0));
                            out.put(o);
                        } catch (Exception ignored) {
                        }
                    }
                }
                final String safe = safeCb(callbackId);
                final String payload = out.toString();
                runOnUiThread(() -> {
                    if (webView == null) return;
                    webView.evaluateJavascript(
                            "window.__coverListResult && window.__coverListResult('"
                                    + safe + "'," + JSONObject.quote(payload) + ")", null);
                });
            });
        }

        private void fetchCoverListInternal(final String titleId,
                                            final CoversCallback callback) {
            if (titleId == null || !titleId.matches("[0-9A-Fa-f]{8}")) {
                callback.done(null);
                return;
            }
            pool.execute(() -> {
                JSONArray covers = null;
                HttpURLConnection conn = null;
                try {
                    URL url = new URL("https://xboxunity.net/Resources/Lib/CoverInfo.php?titleid="
                            + titleId.toUpperCase());
                    conn = (HttpURLConnection) url.openConnection();
                    conn.setConnectTimeout(10000);
                    conn.setReadTimeout(15000);
                    conn.setRequestProperty("User-Agent", UA);
                    if (conn.getResponseCode() == 200) {
                        StringBuilder sb = new StringBuilder();
                        try (InputStream in = conn.getInputStream();
                             BufferedReader r = new BufferedReader(
                                     new InputStreamReader(in, StandardCharsets.UTF_8))) {
                            String line;
                            while ((line = r.readLine()) != null) sb.append(line);
                        }
                        JSONObject root = new JSONObject(sb.toString());
                        covers = root.optJSONArray("Covers");
                        if (covers == null) covers = root.optJSONArray("covers");
                    }
                } catch (Exception ignored) {
                    covers = null;
                } finally {
                    if (conn != null) conn.disconnect();
                }
                callback.done(covers);
            });
        }

        /** Baixa uma imagem de arte e salva na galeria. */
        @JavascriptInterface
        public void downloadImage(final String url, final String filename,
                                  final String callbackId) {
            pool.execute(() -> {
                byte[] bytes = downloadBytes(url, 15 * 1024 * 1024);
                if (bytes == null) {
                    deliverSave(callbackId, false,
                            "Não achei essa imagem pra baixar. Confira a internet e tente de novo.",
                            "");
                    return;
                }
                saveBytes(bytes, filename, artMime(url), false, callbackId);
            });
        }

        /** Salva uma imagem gerada no app (base64) na galeria. */
        @JavascriptInterface
        public void saveImageData(final String base64, final String filename,
                                  final String callbackId) {
            pool.execute(() -> {
                try {
                    byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
                    String mime = filename != null && filename.toLowerCase(Locale.US).endsWith(".png")
                            ? "image/png" : "image/jpeg";
                    saveBytes(bytes, filename, mime, false, callbackId);
                } catch (Exception e) {
                    deliverSave(callbackId, false, "Não consegui salvar a imagem.", "");
                }
            });
        }

        /** Salva um ZIP gerado no app (pacote Aurora) em Downloads. */
        @JavascriptInterface
        public void saveZipData(final String base64, final String filename,
                                final String callbackId) {
            pool.execute(() -> {
                try {
                    byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
                    saveBytes(bytes, filename, "application/zip", true, callbackId);
                } catch (Exception e) {
                    deliverSave(callbackId, false, "Não consegui salvar o pacote.", "");
                }
            });
        }

        /**
         * Baixa uma imagem e devolve como data URL pro app processar
         * (montar pacote Aurora, wallpaper gerado, fundo personalizado).
         */
        @JavascriptInterface
        public void fetchImageData(final String url, final String callbackId) {
            final String safe = safeCb(callbackId);
            pool.execute(() -> {
                byte[] bytes = downloadBytes(url, 15 * 1024 * 1024);
                final String payload = bytes == null ? ""
                        : "data:" + artMime(url) + ";base64,"
                                + Base64.encodeToString(bytes, Base64.NO_WRAP);
                runOnUiThread(() -> {
                    if (webView == null) return;
                    webView.evaluateJavascript(
                            "window.__imageDataResult && window.__imageDataResult('"
                                    + safe + "'," + JSONObject.quote(payload) + ")", null);
                });
            });
        }

        /** Baixa uma capa pro cache offline (mesmo cache da exibicao). */
        @JavascriptInterface
        public void prefetchCover(final String url, final String callbackId) {
            final String safe = safeCb(callbackId);
            pool.execute(() -> {
                boolean ok = false;
                try {
                    if (isCacheableArtUrl(url)) {
                        String clean = stripRetryParam(url);
                        File cached = coverCacheFile(clean);
                        if (cached.exists() && cached.length() > 0) {
                            ok = true;
                        } else {
                            byte[] bytes = downloadBytes(clean, 8 * 1024 * 1024);
                            if (bytes != null && bytes.length > 0) {
                                writeFile(cached, bytes);
                                ok = true;
                            }
                        }
                    }
                } catch (Exception ignored) {
                    ok = false;
                }
                final boolean result = ok;
                runOnUiThread(() -> {
                    if (webView == null) return;
                    webView.evaluateJavascript(
                            "window.__prefetchResult && window.__prefetchResult('"
                                    + safe + "'," + result + ")", null);
                });
            });
        }

        @JavascriptInterface
        public void coverCacheInfo(final String callbackId) {
            final String safe = safeCb(callbackId);
            pool.execute(() -> {
                long bytes = 0;
                int count = 0;
                File[] files = coverCacheDir().listFiles();
                if (files != null) {
                    for (File f : files) {
                        bytes += f.length();
                        count++;
                    }
                }
                final long b = bytes;
                final int c = count;
                runOnUiThread(() -> {
                    if (webView == null) return;
                    webView.evaluateJavascript(
                            "window.__cacheInfoResult && window.__cacheInfoResult('"
                                    + safe + "'," + c + "," + b + ")", null);
                });
            });
        }

        @JavascriptInterface
        public void clearCoverCache(final String callbackId) {
            final String safe = safeCb(callbackId);
            pool.execute(() -> {
                File[] files = coverCacheDir().listFiles();
                if (files != null) for (File f : files) f.delete();
                runOnUiThread(() -> {
                    if (webView == null) return;
                    webView.evaluateJavascript(
                            "window.__cacheInfoResult && window.__cacheInfoResult('"
                                    + safe + "',0,0)", null);
                });
            });
        }

        /* ---- fundo personalizado do app (arte de um jogo) ---- */

        private File customBgFile() {
            return new File(getFilesDir(), "custom-bg.img");
        }

        @JavascriptInterface
        public void saveCustomBgUrl(final String url, final String callbackId) {
            pool.execute(() -> {
                byte[] bytes = downloadBytes(url, 15 * 1024 * 1024);
                boolean ok = false;
                if (bytes != null) {
                    try {
                        writeFile(customBgFile(), bytes);
                        ok = true;
                    } catch (Exception ignored) {
                    }
                }
                deliverSave(callbackId, ok,
                        ok ? "Fundo do app atualizado." : "Não consegui baixar esse fundo.",
                        "");
            });
        }

        @JavascriptInterface
        public void saveCustomBgData(final String base64, final String callbackId) {
            pool.execute(() -> {
                boolean ok = false;
                try {
                    writeFile(customBgFile(), Base64.decode(base64, Base64.DEFAULT));
                    ok = true;
                } catch (Exception ignored) {
                }
                deliverSave(callbackId, ok,
                        ok ? "Fundo do app atualizado." : "Não consegui salvar esse fundo.",
                        "");
            });
        }

        @JavascriptInterface
        public void getCustomBg(final String callbackId) {
            final String safe = safeCb(callbackId);
            pool.execute(() -> {
                String payload = "";
                try {
                    File f = customBgFile();
                    if (f.exists() && f.length() > 0 && f.length() < 15 * 1024 * 1024) {
                        byte[] bytes;
                        try (InputStream in = new FileInputStream(f)) {
                            bytes = readAll(in, 15 * 1024 * 1024);
                        }
                        if (bytes != null) {
                            payload = "data:image/jpeg;base64,"
                                    + Base64.encodeToString(bytes, Base64.NO_WRAP);
                        }
                    }
                } catch (Exception ignored) {
                    payload = "";
                }
                final String result = payload;
                runOnUiThread(() -> {
                    if (webView == null) return;
                    webView.evaluateJavascript(
                            "window.__imageDataResult && window.__imageDataResult('"
                                    + safe + "'," + JSONObject.quote(result) + ")", null);
                });
            });
        }

        @JavascriptInterface
        public void clearCustomBg() {
            pool.execute(() -> {
                try {
                    customBgFile().delete();
                } catch (Exception ignored) {
                }
            });
        }

        /** Abre link legitimo (loja/busca) no navegador. So http/https. */
        @JavascriptInterface
        public void openUrl(final String url) {
            if (url == null || !(url.startsWith("https://") || url.startsWith("http://"))) return;
            runOnUiThread(() -> {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                } catch (Exception ignored) {}
            });
        }

        /**
         * Sinopse sob demanda: introducao COMPLETA da Wikipedia (pt, depois
         * en) via API MediaWiki (prop=extracts, exintro). Devolve
         * {candidates:[{lang,type,description,extract,disambig}]} pro app
         * validar (anti-desambiguacao) e limpar o texto. Para de buscar
         * assim que acha um texto que claramente e de jogo.
         */
        @JavascriptInterface
        public void fetchWiki(final String title, final String callbackId) {
            pool.execute(() -> {
                org.json.JSONArray candidates = new org.json.JSONArray();
                if (title != null && !title.trim().isEmpty()) {
                    String[][] tries = {
                        {"pt", title},
                        {"pt", title + " (jogo eletr\u00f4nico)"},
                        {"en", title + " (video game)"},
                        {"en", title}
                    };
                    for (String[] t : tries) {
                        JSONObject r = wikiExtract(t[0], t[1]);
                        if (r != null) {
                            candidates.put(r);
                            String low = (r.optString("description", "") + " "
                                    + r.optString("extract", "")).toLowerCase();
                            if (!r.optBoolean("disambig", false)
                                    && (low.contains("video game")
                                        || low.contains("jogo eletr")
                                        || low.contains("jogo de v\u00eddeo")
                                        || low.contains("xbox"))) {
                                break;
                            }
                        }
                    }
                }
                JSONObject result = new JSONObject();
                try { result.put("candidates", candidates); } catch (Exception ignored) {}
                final String payload = result.toString();
                final String safeCb = safeCb(callbackId);
                runOnUiThread(() -> {
                    if (webView == null) return;
                    webView.evaluateJavascript(
                            "window.__wikiResult && window.__wikiResult('"
                                    + safeCb + "'," + payload + ")", null);
                });
            });
        }

        private JSONObject wikiExtract(String lang, String pageTitle) {
            HttpURLConnection conn = null;
            try {
                String enc = URLEncoder.encode(pageTitle, "UTF-8");
                URL url = new URL("https://" + lang + ".wikipedia.org/w/api.php"
                        + "?action=query&prop=extracts%7Cpageprops%7Cdescription"
                        + "&exintro=1&explaintext=1&exsectionformat=plain"
                        + "&ppprop=disambiguation&redirects=1"
                        + "&format=json&formatversion=2&titles=" + enc);
                conn = (HttpURLConnection) url.openConnection();
                conn.setConnectTimeout(8000);
                conn.setReadTimeout(12000);
                conn.setRequestProperty("User-Agent", UA);
                conn.setRequestProperty("Accept", "application/json");
                if (conn.getResponseCode() != 200) return null;
                StringBuilder sb = new StringBuilder();
                try (InputStream in = conn.getInputStream();
                     BufferedReader r = new BufferedReader(
                             new InputStreamReader(in, StandardCharsets.UTF_8))) {
                    char[] buf = new char[8192];
                    int n;
                    while ((n = r.read(buf)) > 0 && sb.length() < 400000) {
                        sb.append(buf, 0, n);
                    }
                }
                JSONObject root = new JSONObject(sb.toString());
                org.json.JSONArray pages = root.optJSONObject("query") == null
                        ? null : root.optJSONObject("query").optJSONArray("pages");
                if (pages == null || pages.length() == 0) return null;
                JSONObject page = pages.optJSONObject(0);
                if (page == null || page.has("missing")) return null;
                String extract = page.optString("extract", "");
                if (extract.length() < 70) return null;
                if (extract.length() > 9000) extract = extract.substring(0, 9000);
                JSONObject props = page.optJSONObject("pageprops");
                JSONObject out = new JSONObject();
                out.put("lang", lang);
                out.put("type", "standard");
                out.put("description", page.optString("description", ""));
                out.put("extract", extract);
                out.put("disambig", props != null && props.has("disambiguation"));
                return out;
            } catch (Exception ignored) {
                return null;
            } finally {
                if (conn != null) conn.disconnect();
            }
        }

        /**
         * Conta Xbox via OpenXBL: GET autenticado com a chave pessoal do
         * proprio usuario (header X-Authorization). So caminhos conhecidos
         * da API sao aceitos. Devolve (status HTTP, corpo) pro app tratar;
         * status 0 = sem rede/timeout. A chave nunca e registrada em log.
         */
        @JavascriptInterface
        public void fetchXbox(final String path, final String apiKey, final String callbackId) {
            final String safeCb = safeCb(callbackId);
            boolean okPath = path != null && path.matches(
                "/(account|player/titleHistory/[0-9]+|achievements/player/[0-9]+"
                + "|achievements/x360/[0-9]+/title/[0-9]+)");
            if (!okPath || apiKey == null || apiKey.trim().isEmpty()) {
                deliverXbox(safeCb, 400, "");
                return;
            }
            final String key = apiKey.trim();
            pool.execute(() -> {
                int status = 0;
                String body = "";
                HttpURLConnection conn = null;
                try {
                    URL url = new URL("https://api.xbl.io/v2" + path);
                    conn = (HttpURLConnection) url.openConnection();
                    conn.setConnectTimeout(15000);
                    conn.setReadTimeout(30000);
                    conn.setRequestProperty("X-Authorization", key);
                    conn.setRequestProperty("Accept", "application/json");
                    conn.setRequestProperty("Accept-Language", "pt-BR");
                    conn.setRequestProperty("User-Agent", UA);
                    status = conn.getResponseCode();
                    InputStream in = status >= 200 && status < 300
                            ? conn.getInputStream() : conn.getErrorStream();
                    if (in != null) {
                        StringBuilder sb = new StringBuilder();
                        try (BufferedReader r = new BufferedReader(
                                new InputStreamReader(in, StandardCharsets.UTF_8))) {
                            char[] buf = new char[8192];
                            int n;
                            while ((n = r.read(buf)) > 0 && sb.length() < 6000000) {
                                sb.append(buf, 0, n);
                            }
                        }
                        body = sb.toString();
                    }
                } catch (Exception ignored) {
                    status = 0;
                    body = "";
                } finally {
                    if (conn != null) conn.disconnect();
                }
                deliverXbox(safeCb, status, body);
            });
        }

        private void deliverXbox(final String safeCb, final int status, final String body) {
            runOnUiThread(() -> {
                if (webView == null) return;
                webView.evaluateJavascript(
                        "window.__xboxResult && window.__xboxResult('"
                                + safeCb + "'," + status + ","
                                + JSONObject.quote(body == null ? "" : body) + ")", null);
            });
        }

        /**
         * Le a area de transferencia SO quando o usuario toca em
         * "Colar da area de transferencia" no assistente de conexao.
         */
        @JavascriptInterface
        public void getClipboard(final String callbackId) {
            final String safeCb = safeCb(callbackId);
            runOnUiThread(() -> {
                String text = "";
                try {
                    ClipboardManager cm = (ClipboardManager)
                            getSystemService(Context.CLIPBOARD_SERVICE);
                    if (cm != null && cm.hasPrimaryClip()) {
                        ClipData clip = cm.getPrimaryClip();
                        if (clip != null && clip.getItemCount() > 0) {
                            CharSequence cs = clip.getItemAt(0).coerceToText(MainActivity.this);
                            if (cs != null) text = cs.toString();
                        }
                    }
                } catch (Exception ignored) {
                    text = "";
                }
                if (text.length() > 500) text = text.substring(0, 500);
                if (webView == null) return;
                webView.evaluateJavascript(
                        "window.__clipboardResult && window.__clipboardResult('"
                                + safeCb + "'," + JSONObject.quote(text) + ")", null);
            });
        }

        private void deliver(final String callbackId, final String coverId) {
            runOnUiThread(() -> {
                if (webView == null) return;
                String safeCb = safeCb(callbackId);
                String safeCid = coverId == null ? "" : coverId.replaceAll("[^0-9]", "");
                webView.evaluateJavascript(
                        "window.__coverInfoResult && window.__coverInfoResult('"
                                + safeCb + "','" + safeCid + "')", null);
            });
        }
    }
}
