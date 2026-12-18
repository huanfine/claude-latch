package com.huanfine.claudechecker;

public enum Verdict {
    OK("ok", "通过"),
    WARN("warn", "注意"),
    FAIL("fail", "未通过"),
    SKIP("skip", "跳过");

    public final String raw;
    public final String label;

    Verdict(String raw, String label) {
        this.raw = raw;
        this.label = label;
    }
}
