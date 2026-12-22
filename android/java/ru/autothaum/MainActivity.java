package ru.autothaum;

import android.app.Activity;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.HashMap;

/** Окно с программой: страница лежит внутри APK, интернет не используется. */
public class MainActivity extends Activity {
    private static final String HOST = "autothaum.local";
    private static final int PICK = 1, SHOT = 2;
    private WebView web;
    private ValueCallback<Uri[]> waiting;
    private volatile Uri shared;
    private boolean ready;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        web.setBackgroundColor(0xff3a2a1b);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setTextZoom(100);
        web.addJavascriptInterface(new Bridge(), "Android");
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) { return serve(r.getUrl()); }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !HOST.equals(r.getUrl().getHost()); }
            @Override public void onPageFinished(WebView v, String u) { ready = true; }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (waiting != null) waiting.onReceiveValue(null);
                waiting = cb;
                try {
                    if (p.isCaptureEnabled()) {
                        Uri u = Files.uri(Files.PHOTO);
                        new File(getCacheDir(), Files.PHOTO).delete();
                        Intent i = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, u);
                        i.setClipData(ClipData.newRawUri("", u));
                        i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        startActivityForResult(i, SHOT);
                    } else {
                        Intent i = new Intent(Intent.ACTION_GET_CONTENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE);
                        startActivityForResult(Intent.createChooser(i, "Скриншот"), PICK);
                    }
                } catch (Exception e) {
                    waiting = null;
                    cb.onReceiveValue(null);
                    say("Не удалось открыть " + (p.isCaptureEnabled() ? "камеру" : "галерею") + ".");
                }
                return true;
            }
        });
        setContentView(web);
        if (b == null) take(getIntent());
        web.loadUrl("https://" + HOST + "/index.html");
    }

    private void say(String t) { web.evaluateJavascript("status(" + org.json.JSONObject.quote(t) + ")", null); }

    /** Картинка, присланная через «Поделиться». */
    private boolean take(Intent i) {
        if (i == null || !Intent.ACTION_SEND.equals(i.getAction())) return false;
        Uri u = i.getParcelableExtra(Intent.EXTRA_STREAM);
        if (u == null || !"content".equals(u.getScheme())) return false;
        shared = u;
        return true;
    }

    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        if (take(i) && ready) web.evaluateJavascript("onShared()", null);
    }

    @Override protected void onActivityResult(int code, int res, Intent d) {
        ValueCallback<Uri[]> cb = waiting;
        waiting = null;
        if (cb == null) return;
        Uri[] out = null;
        if (res == RESULT_OK) {
            if (code == SHOT && new File(getCacheDir(), Files.PHOTO).length() > 0) out = new Uri[]{Files.uri(Files.PHOTO)};
            else if (code == PICK && d != null && d.getData() != null) out = new Uri[]{d.getData()};
        }
        cb.onReceiveValue(out);
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("onBack()", new ValueCallback<String>() {
            @Override public void onReceiveValue(String v) { if (!"\"ok\"".equals(v)) finish(); }
        });
    }

    private WebResourceResponse serve(Uri u) {
        String p = u.getPath() == null ? "" : u.getPath().replaceFirst("^/", "");
        try {
            if (!HOST.equals(u.getHost())) throw new Exception();
            if (p.equals("shared")) {
                Uri s = shared;
                shared = null;
                return new WebResourceResponse("image/*", null, getContentResolver().openInputStream(s));
            }
            String mime = p.endsWith(".html") ? "text/html" : p.endsWith(".js") ? "application/javascript" : "image/png";
            InputStream in = getAssets().open(p);
            return new WebResourceResponse(mime, mime.startsWith("image") ? null : "utf-8", in);
        } catch (Exception e) {
            return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", new HashMap<String, String>(), new ByteArrayInputStream(new byte[0]));
        }
    }

    private void sharePng(byte[] png) throws Exception {
        try (FileOutputStream f = new FileOutputStream(new File(getCacheDir(), Files.SHARE))) { f.write(png); }
        Uri u = Files.uri(Files.SHARE);
        Intent i = new Intent(Intent.ACTION_SEND).setType("image/png").putExtra(Intent.EXTRA_STREAM, u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        i.setClipData(ClipData.newRawUri("", u));
        startActivity(Intent.createChooser(i, "Поделиться схемой"));
    }

    class Bridge {
        @JavascriptInterface public boolean hasShared() { return shared != null; }

        @JavascriptInterface public String save(String b64, String name) {
            try {
                byte[] png = Base64.decode(b64, Base64.DEFAULT);
                if (Build.VERSION.SDK_INT < 29) {       // старый Android: сохранить можно через «Поделиться»
                    sharePng(png);
                    return "Выберите, куда сохранить схему.";
                }
                ContentValues v = new ContentValues();
                v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
                v.put(MediaStore.MediaColumns.MIME_TYPE, "image/png");
                v.put(MediaStore.MediaColumns.RELATIVE_PATH, "Pictures/AutoThaum");
                Uri u = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, v);
                try (OutputStream o = getContentResolver().openOutputStream(u)) { o.write(png); }
                return "Схема сохранена в галерею, альбом AutoThaum.";
            } catch (Exception e) {
                return "Не удалось сохранить схему: " + e.getMessage();
            }
        }

        @JavascriptInterface public void openReleases() {       // страница новой версии на GitHub - во внешнем браузере
            runOnUiThread(new Runnable() { @Override public void run() {
                try {
                    startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW,
                            android.net.Uri.parse("https://github.com/ismn3505/AutoThaum/releases/latest")));
                } catch (Exception e) { say("Не удалось открыть браузер."); }
            } });
        }

        @JavascriptInterface public void share(String b64) {
            try {
                sharePng(Base64.decode(b64, Base64.DEFAULT));
            } catch (final Exception e) {
                runOnUiThread(new Runnable() { @Override public void run() { say("Не удалось поделиться схемой."); } });
            }
        }
    }
}
