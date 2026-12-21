package app.day100.mobile;

import android.app.Activity;
import android.app.AlertDialog;
import android.webkit.WebResourceError;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Collections;

/** UI and illustrations live inside the APK. The HTTP demo uses a same-origin launch page. */
public final class MainActivity extends Activity {
    private WebView web;
    private static final Uri server = Uri.parse(BuildData.ORIGIN);

    private static final boolean lan = "http".equals(server.getScheme());
    private static final String start = BuildData.ORIGIN + (lan ? "/android-launch" : "/");

    private static boolean sameServer(Uri uri) {
        return server.getScheme().equals(uri.getScheme())
                && server.getEncodedAuthority().equals(uri.getEncodedAuthority());
    }

    private static WebResourceResponse missing() {
        return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found",
                Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
    }

    private class Client extends WebViewClient {
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
            Uri uri = req.getUrl();
            if (!req.isForMainFrame()) return true;
            if (sameServer(uri)) return uri.getPath() == null || uri.getPath().startsWith("/api/");
            String host = uri.getHost();
            if ("https".equals(uri.getScheme()) && uri.getUserInfo() == null &&
                    ("www.nhs.uk".equals(host) || "www.mayoclinic.org".equals(host)
                    || "www.bilibili.com".equals(host) || "www.youtube.com".equals(host)
                    || "youtu.be".equals(host) || "v.qq.com".equals(host)
                    || "www.douyin.com".equals(host) || "mp.weixin.qq.com".equals(host)
                    || "github.com".equals(host))) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (ActivityNotFoundException error) {
                    Toast.makeText(MainActivity.this, "未找到可用的浏览器", Toast.LENGTH_SHORT).show();
                }
            }
            return true;
        }

        @Override public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError error) {
            if (!req.isForMainFrame() || !lan || isFinishing() || isDestroyed()) return;
            new AlertDialog.Builder(MainActivity.this)
                .setTitle("连接不上演示服务")
                .setMessage("请将手机和电脑连到同一 Wi-Fi，确认电脑上的演示服务正在运行。")
                .setPositiveButton("重新连接", (dialog, which) -> view.loadUrl(start))
                .setNegativeButton("退出", (dialog, which) -> finish())
                .setCancelable(false)
                .show();
        }

        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            Uri uri = req.getUrl();
            String path = uri.getPath();
            if (!sameServer(uri) || path == null || path.contains("..") || path.contains("\\")
                    || path.indexOf(0) >= 0) return missing();
            if (path.startsWith("/api/v1/admin")) return missing();
            if (path.startsWith("/api/v1/") || path.equals("/health")) {
                return req.isForMainFrame() ? missing() : null;
            }
            if (!"GET".equals(req.getMethod())) return missing();
            // Let the media stack handle same-origin byte ranges and seeking.
            if (!req.isForMainFrame() && path.startsWith("/lessons/") && path.endsWith(".mp4")) return null;
            String mime;
            if (req.isForMainFrame()) {
                // Establish the LAN address space before the first API fetch in a non-secure context.
                if (lan && "/android-launch".equals(path)) return null;
                path = "/index.html";
                mime = "text/html";
            } else if (path.startsWith("/assets/") && path.endsWith(".js")) {
                mime = "application/javascript";
            } else if (path.startsWith("/assets/") && path.endsWith(".css")) {
                mime = "text/css";
            } else if (path.startsWith("/movements/") && path.endsWith(".webp")) {
                mime = "image/webp";
            } else if (path.equals("/apple-touch-icon.png")
                    || (path.startsWith("/icons/") && path.endsWith(".png"))) {
                mime = "image/png";
            } else if (path.equals("/icon.svg")) {
                mime = "image/svg+xml";
            } else if (path.equals("/manifest.webmanifest")) {
                mime = "application/manifest+json";
            } else return missing();
            try {
                String csp = "default-src 'self'; script-src 'self'; connect-src 'self'; "
                        + "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                        + "frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'self'";
                return new WebResourceResponse(mime, mime.startsWith("image/") ? null : "UTF-8",
                        200, "OK", Collections.singletonMap("Content-Security-Policy", csp),
                        getAssets().open(path.substring(1)));
            } catch (IOException error) {
                return missing();
            }
        }
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        setContentView(web);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            getWindow().getDecorView().setOnApplyWindowInsetsListener((view, insets) -> {
                Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return WindowInsets.CONSUMED;
            });
            int bars = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            web.post(() -> {
                WindowInsetsController controller = web.getWindowInsetsController();
                if (controller != null) controller.setSystemBarsAppearance(bars, bars);
            });
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                    | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        }
        getWindow().setStatusBarColor(0xfff7f8f6);
        getWindow().setNavigationBarColor(0xffffffff);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setWebViewClient(new Client());
        web.loadUrl(start);
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("(function(){const d=document.querySelector('[role=dialog]');"
                + "if(!d)return false; const b=d.querySelector('[aria-label=关闭]');"
                + "if(!b)return false;b.click();return true;})()", v -> {
            if ("true".equals(v)) return;
            if (web.canGoBack()) web.goBack(); else moveTaskToBack(true);
        });
    }

    @Override protected void onPause() {
        web.onPause();
        CookieManager.getInstance().flush();
        super.onPause();
    }

    @Override protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }
}
