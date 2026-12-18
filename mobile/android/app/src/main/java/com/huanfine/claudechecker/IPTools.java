package com.huanfine.claudechecker;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Iterator;

/** 移植自核心 ip_key / ip_show / ip_class，口径保持一致。 */
public class IPTools {
    public enum Kind { RESIDENTIAL, HOSTING, UNKNOWN }

    private static final String[] RESIDENTIAL = {
            "comcast", "at&t", "verizon", "spectrum", "charter", "cox", "t-mobile", "cable", "esidential",
            "centurylink", "frontier", "windstream", "mediacom", "suddenlink",
            "ntt", "kddi", "softbank", "iij", "ocn", "so-net",
            "koreatelecom", "ktcorp", "skbroadband", "sktelecom", "lgu+", "lgpowercomm", "dacom",
            "hinet", "chunghwa", "kbro", "taiwan", "fareastone", "datacommunication",
            "singtel", "starhub", "m1limited",
            "hkt", "pccw", "hkbn", "hgc",
            "britishtelecom", "btgroup", "skybroadband", "virginmedia", "talktalk", "vodafone",
            "deutschetelekom", "telefonicagermany", "o2germany",
            "bellcanada", "rogers", "telus", "shawcommunications",
            "telstra", "optus", "tpg", "iinet"
    };

    private static final String[] HOSTING = {
            "hosting", "datacenter", "datacentre", "colocation", "colocrossing", "server", "vps",
            "cloud", "dedicated", "backbone", "transit", "cdn", "telehouse", "equinix",
            "digitalocean", "linode", "vultr", "hetzner", "ovh", "leaseweb", "racknerd",
            "choopa", "contabo", "amazon", "google", "microsoft", "alibaba", "tencent"
    };

    /** 出口身份：v4 原样；v6 取 /64 前缀（前 4 段）。 */
    public static String ipKey(String ip) {
        if (ip == null || ip.isEmpty()) return "";
        if (ip.contains(":")) {
            String[] parts = ip.split(":", -1);
            StringBuilder sb = new StringBuilder("v6:");
            for (int i = 0; i < Math.min(4, parts.length); i++) {
                if (i > 0) sb.append(':');
                sb.append(parts[i]);
            }
            return sb.toString();
        }
        return "v4:" + ip;
    }

    public static String ipShow(String key) {
        if (key == null) return "";
        if (key.startsWith("v4:") || key.startsWith("v6:")) return key.substring(3);
        return key;
    }

    public static Kind classify(String org) {
        if (org == null) return Kind.UNKNOWN;
        String o = org.toLowerCase().replace(" ", "").replace(",", "");
        if (o.isEmpty()) return Kind.UNKNOWN;
        for (String p : RESIDENTIAL) {
            if (o.contains(p)) return Kind.RESIDENTIAL;
        }
        for (String p : HOSTING) {
            if (o.contains(p)) return Kind.HOSTING;
        }
        return Kind.UNKNOWN;
    }

    public static JSONObject parse(String body) {
        if (body == null || body.isEmpty()) return null;
        try {
            return new JSONObject(body);
        } catch (Exception e) {
            return null;
        }
    }

    /** 递归查找 key（对齐桌面端压平 JSON 后取字段的做法）。 */
    public static Object field(Object obj, String key) {
        if (obj instanceof JSONObject) {
            JSONObject jo = (JSONObject) obj;
            if (jo.has(key) && !jo.isNull(key)) return jo.opt(key);
            Iterator<String> it = jo.keys();
            while (it.hasNext()) {
                Object found = field(jo.opt(it.next()), key);
                if (found != null) return found;
            }
        } else if (obj instanceof JSONArray) {
            JSONArray ja = (JSONArray) obj;
            for (int i = 0; i < ja.length(); i++) {
                Object found = field(ja.opt(i), key);
                if (found != null) return found;
            }
        }
        return null;
    }

    public static boolean boolField(Object obj, String key) {
        Object v = field(obj, key);
        if (v instanceof Boolean) return (Boolean) v;
        if (v instanceof String) return "true".equalsIgnoreCase((String) v);
        return false;
    }

    public static String stringField(Object obj, String key) {
        Object v = field(obj, key);
        if (v instanceof String) return (String) v;
        if (v instanceof Number) return v.toString();
        return "";
    }

    public static Integer intField(Object obj, String key) {
        Object v = field(obj, key);
        if (v instanceof Number) return ((Number) v).intValue();
        if (v instanceof String) {
            try {
                return Integer.parseInt((String) v);
            } catch (Exception ignored) {
            }
        }
        return null;
    }
}
