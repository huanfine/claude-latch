package com.huanfine.claudechecker;

public class CheckResult {
    public final CheckId id;
    public final Verdict verdict;
    public final String detail;

    public CheckResult(CheckId id, Verdict verdict, String detail) {
        this.id = id;
        this.verdict = verdict;
        this.detail = detail == null ? "" : detail;
    }

    /** 与桌面版 checkdetail 文本行同构：名称=verdict:detail。 */
    public String line() {
        return id.title + "=" + verdict.raw + ":" + detail;
    }
}
