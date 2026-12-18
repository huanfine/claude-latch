package com.huanfine.claudechecker;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/** 极简 HTTP 探测：只发 GET、不缓存；status=0 表示连接失败/超时（对齐桌面 curl 的 000）。 */
public class Prober {
    public static final String UA_IOS_STYLE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)";
    public static final String UA_DEFAULT = "ClaudeChecker-Mobile/0.1 (Android)";

    public static class Outcome {
        public final int status;
        public final String body;
        public final int elapsedMs;

        Outcome(int status, String body, int elapsedMs) {
            this.status = status;
            this.body = body;
            this.elapsedMs = elapsedMs;
        }
    }

    public static Outcome get(String urlString, int timeoutSec) {
        return get(urlString, timeoutSec, UA_DEFAULT);
    }

    public static Outcome get(String urlString, int timeoutSec, String ua) {
        HttpURLConnection conn = null;
        long start = System.currentTimeMillis();
        try {
            URL url = new URL(urlString);
            conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("GET");
            conn.setConnectTimeout(timeoutSec * 1000);
            conn.setReadTimeout(timeoutSec * 1000);
            conn.setInstanceFollowRedirects(true);
            conn.setRequestProperty("User-Agent", ua);
            conn.setRequestProperty("Cache-Control", "no-cache");
            conn.setUseCaches(false);
            int code = conn.getResponseCode();
            InputStream is = code >= 400 ? conn.getErrorStream() : conn.getInputStream();
            String body = "";
            if (is != null) {
                ByteArrayOutputStream bos = new ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                int n;
                int total = 0;
                while ((n = is.read(buf)) > 0) {
                    if (total < 256 * 1024) {
                        bos.write(buf, 0, Math.min(n, 256 * 1024 - total));
                    }
                    total += n;
                    if (total >= 256 * 1024) break;
                }
                is.close();
                body = new String(bos.toByteArray(), StandardCharsets.UTF_8);
            }
            int elapsed = (int) (System.currentTimeMillis() - start);
            return new Outcome(code, body, elapsed);
        } catch (Exception e) {
            return new Outcome(0, "", 0);
        } finally {
            if (conn != null) conn.disconnect();
        }
    }
}
