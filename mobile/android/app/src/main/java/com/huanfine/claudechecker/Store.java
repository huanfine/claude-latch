package com.huanfine.claudechecker;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

import java.util.Iterator;

/** 手机端本地状态：目标环境三件套 + 固定出口基线 + 7 天出口历史。 */
public class Store {
    public static final String[] COUNTRIES = {"US", "JP", "TW", "HK", "SG", "GB", "DE", "FR", "KR", "AU", "CA"};

    private final SharedPreferences prefs;

    public Store(Context context) {
        prefs = context.getSharedPreferences("claude_checker", Context.MODE_PRIVATE);
    }

    /** 与核心 default_tz_for 一致。 */
    public static String defaultTimezone(String country) {
        switch (country) {
            case "US": return "America/New_York";
            case "JP": return "Asia/Tokyo";
            case "TW": return "Asia/Taipei";
            case "HK": return "Asia/Hong_Kong";
            case "SG": return "Asia/Singapore";
            case "GB": return "Europe/London";
            case "DE": return "Europe/Berlin";
            case "FR": return "Europe/Paris";
            case "KR": return "Asia/Seoul";
            case "AU": return "Australia/Sydney";
            case "CA": return "America/Toronto";
            default: return "America/New_York";
        }
    }

    /** 与核心 locale_for 一致。 */
    public static String defaultLocale(String country) {
        switch (country) {
            case "US": return "en_US";
            case "JP": return "ja_JP";
            case "TW": return "zh_TW";
            case "HK": return "zh_HK";
            case "SG": return "en_SG";
            case "GB": return "en_GB";
            case "DE": return "de_DE";
            case "FR": return "fr_FR";
            case "KR": return "ko_KR";
            case "AU": return "en_AU";
            case "CA": return "en_CA";
            default: return "en_US";
        }
    }

    public String country() {
        return prefs.getString("target.country", "US");
    }

    public String timezone() {
        return prefs.getString("target.timezone", defaultTimezone(country()));
    }

    public String locale() {
        return prefs.getString("target.locale", defaultLocale(country()));
    }

    public void setCountry(String country) {
        prefs.edit()
                .putString("target.country", country)
                .putString("target.timezone", defaultTimezone(country))
                .putString("target.locale", defaultLocale(country))
                .apply();
    }

    public String baselineKey() {
        return prefs.getString("baseline.key", "");
    }

    public String baselineIP() {
        return prefs.getString("baseline.ip", "");
    }

    public long baselineSince() {
        return prefs.getLong("baseline.since", 0L);
    }

    public void setBaseline(String key, String ip, long now) {
        prefs.edit()
                .putString("baseline.key", key)
                .putString("baseline.ip", ip)
                .putLong("baseline.since", now)
                .apply();
    }

    public void resetBaseline() {
        prefs.edit()
                .remove("baseline.key")
                .remove("baseline.ip")
                .remove("baseline.since")
                .apply();
    }

    /** 记录 7 天内的出口身份，返回窗口内去重个数（含本次）。 */
    public int recordEgress(String key, long now) {
        JSONObject old;
        try {
            old = new JSONObject(prefs.getString("egress.history", "{}"));
        } catch (Exception e) {
            old = new JSONObject();
        }
        JSONObject pruned = new JSONObject();
        long cutoff = now - 7L * 86400L;
        Iterator<String> it = old.keys();
        while (it.hasNext()) {
            String k = it.next();
            long t = old.optLong(k, 0L);
            if (t >= cutoff) {
                try {
                    pruned.put(k, t);
                } catch (Exception ignored) {
                }
            }
        }
        try {
            pruned.put(key, now);
        } catch (Exception ignored) {
        }
        prefs.edit().putString("egress.history", pruned.toString()).apply();
        return pruned.length();
    }
}
