package com.huanfine.claudechecker;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.EnumMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorCompletionService;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final int COL_OK = 0xFF2E7D32;
    private static final int COL_WARN = 0xFFEF6C00;
    private static final int COL_FAIL = 0xFFC62828;
    private static final int COL_SKIP = 0xFF757575;
    private static final int COL_TEXT = 0xFF1A1A1A;
    private static final int COL_SUB = 0xFF6B7280;
    private static final int COL_BG = 0xFFF2F3F5;
    private static final int COL_CARD = 0xFFFFFFFF;
    private static final int COL_ACCENT = 0xFF1F6FEB;

    private final ExecutorService pool = Executors.newCachedThreadPool();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Map<CheckId, CheckResult> results = new EnumMap<>(CheckId.class);
    private final Map<CheckId, RowHolder> rows = new EnumMap<>(CheckId.class);

    private Store store;
    private boolean running = false;
    private long lastRun = 0;

    private TextView bannerIcon;
    private TextView bannerTitle;
    private TextView bannerTime;
    private TextView bannerSummary;
    private TextView bannerTarget;
    private TextView refreshButton;

    private static class RowHolder {
        LinearLayout root;
        TextView dot;
        TextView title;
        TextView verdict;
        TextView detail;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        store = new Store(this);
        setContentView(buildUi());
        refresh();
    }

    // ---------------- UI ----------------

    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }

    private TextView text(String s, float sp, int color, boolean bold) {
        TextView tv = new TextView(this);
        tv.setText(s);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        tv.setTextColor(color);
        if (bold) tv.setTypeface(Typeface.DEFAULT_BOLD);
        return tv;
    }

    private TextView textBtn(String label, Runnable action) {
        TextView tv = text(label, 15, COL_ACCENT, true);
        tv.setPadding(dp(8), dp(6), dp(8), dp(6));
        tv.setOnClickListener(v -> action.run());
        return tv;
    }

    private LinearLayout card() {
        LinearLayout v = new LinearLayout(this);
        v.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(COL_CARD);
        bg.setCornerRadius(dp(12));
        v.setBackground(bg);
        return v;
    }

    private View buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(COL_BG);

        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(12), dp(16), dp(28));

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        TextView appTitle = text("环境检查器", 20, COL_TEXT, true);
        appTitle.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        header.addView(appTitle);
        header.addView(textBtn("设置", this::openSettings));
        refreshButton = textBtn("重新检查", this::refresh);
        header.addView(refreshButton);
        content.addView(header);

        LinearLayout banner = card();
        banner.setPadding(dp(14), dp(14), dp(14), dp(14));
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        blp.topMargin = dp(10);
        banner.setLayoutParams(blp);

        LinearLayout bannerTop = new LinearLayout(this);
        bannerTop.setOrientation(LinearLayout.HORIZONTAL);
        bannerTop.setGravity(Gravity.CENTER_VERTICAL);
        bannerIcon = text("·", 18, COL_SUB, true);
        bannerTitle = text("尚未检测", 17, COL_TEXT, true);
        bannerTitle.setPadding(dp(6), 0, 0, 0);
        bannerTitle.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        bannerTime = text("", 12, COL_SUB, false);
        bannerTop.addView(bannerIcon);
        bannerTop.addView(bannerTitle);
        bannerTop.addView(bannerTime);
        banner.addView(bannerTop);

        bannerSummary = text("", 14, COL_SUB, false);
        bannerSummary.setPadding(0, dp(6), 0, 0);
        banner.addView(bannerSummary);

        bannerTarget = text("", 12, COL_SUB, false);
        bannerTarget.setPadding(0, dp(4), 0, 0);
        banner.addView(bannerTarget);
        content.addView(banner);

        for (CheckId id : CheckId.values()) {
            RowHolder h = new RowHolder();
            h.root = card();
            h.root.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            rlp.topMargin = dp(8);
            h.root.setLayoutParams(rlp);
            h.root.setPadding(dp(12), dp(12), dp(12), dp(12));

            h.dot = text("●", 14, COL_SUB, false);
            h.dot.setPadding(0, dp(2), dp(8), 0);
            h.root.addView(h.dot);

            LinearLayout col = new LinearLayout(this);
            col.setOrientation(LinearLayout.VERTICAL);
            col.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

            LinearLayout titleRow = new LinearLayout(this);
            titleRow.setOrientation(LinearLayout.HORIZONTAL);
            h.title = text(id.title, 15, COL_TEXT, true);
            h.title.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            h.verdict = text("待检测", 12, COL_SUB, true);
            titleRow.addView(h.title);
            titleRow.addView(h.verdict);
            col.addView(titleRow);

            h.detail = text("等待检测…", 13, COL_SUB, false);
            h.detail.setPadding(0, dp(3), 0, 0);
            col.addView(h.detail);

            h.root.addView(col);
            rows.put(id, h);
            content.addView(h.root);
        }

        TextView copy = textBtn("复制文本报告", this::copyReport);
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        clp.topMargin = dp(14);
        copy.setLayoutParams(clp);
        copy.setGravity(Gravity.CENTER);
        content.addView(copy);

        TextView note = text("只读监测：本 App 只做探测，不修改任何系统设置。跳过项在手机端不可验证，不代表通过。",
                12, COL_SUB, false);
        note.setGravity(Gravity.CENTER);
        note.setPadding(dp(8), dp(10), dp(8), 0);
        content.addView(note);

        scroll.addView(content);
        return scroll;
    }

    // ---------------- 状态与渲染 ----------------

    private int colorFor(Verdict verdict) {
        switch (verdict) {
            case OK: return COL_OK;
            case WARN: return COL_WARN;
            case FAIL: return COL_FAIL;
            default: return COL_SKIP;
        }
    }

    private void renderBanner() {
        int ok = 0, warn = 0, fail = 0, skip = 0;
        boolean anyFail = false, anyWarn = false;
        for (CheckResult r : results.values()) {
            switch (r.verdict) {
                case OK: ok++; break;
                case WARN: warn++; anyWarn = true; break;
                case FAIL: fail++; anyFail = true; break;
                default: skip++; break;
            }
        }
        if (running) {
            bannerIcon.setText("…");
            bannerIcon.setTextColor(COL_SUB);
            bannerTitle.setText("检测中…");
            bannerSummary.setText("正在采样出口 IP …");
        } else if (results.isEmpty()) {
            bannerIcon.setText("·");
            bannerIcon.setTextColor(COL_SUB);
            bannerTitle.setText("尚未检测");
            bannerSummary.setText("");
        } else {
            String title;
            String icon;
            int color;
            if (anyFail) {
                title = "环境未通过";
                icon = "✕";
                color = COL_FAIL;
            } else if (anyWarn) {
                title = "有项需要关注";
                icon = "!";
                color = COL_WARN;
            } else {
                title = "当前环境通过";
                icon = "✓";
                color = COL_OK;
            }
            bannerIcon.setText(icon);
            bannerIcon.setTextColor(color);
            bannerTitle.setText(title);
            bannerSummary.setText("通过 " + ok + " · 注意 " + warn + " · 未通过 " + fail + " · 跳过 " + skip);
        }
        bannerTime.setText(lastRun > 0 ? new SimpleDateFormat("HH:mm", Locale.getDefault()).format(new Date(lastRun)) : "");
        bannerTarget.setText("目标：" + store.country() + " · " + store.timezone() + " · " + store.locale());
    }

    private void renderRow(CheckResult r) {
        RowHolder h = rows.get(r.id);
        if (h == null) return;
        int color = colorFor(r.verdict);
        h.dot.setTextColor(color);
        h.verdict.setText(r.verdict.label);
        h.verdict.setTextColor(color);
        if (TextUtils.isEmpty(r.detail)) {
            h.detail.setVisibility(View.GONE);
        } else {
            h.detail.setVisibility(View.VISIBLE);
            h.detail.setText(r.detail);
        }
    }

    private void postResult(CheckResult r) {
        main.post(() -> {
            results.put(r.id, r);
            renderRow(r);
            renderBanner();
        });
    }

    // ---------------- 检查流程 ----------------

    private void refresh() {
        if (running) return;
        running = true;
        lastRun = 0;
        results.clear();
        for (CheckId id : CheckId.values()) {
            RowHolder h = rows.get(id);
            if (h != null) {
                h.dot.setTextColor(COL_SUB);
                h.verdict.setText("待检测");
                h.verdict.setTextColor(COL_SUB);
                h.detail.setVisibility(View.VISIBLE);
                h.detail.setText("等待检测…");
            }
        }
        refreshButton.setEnabled(false);
        refreshButton.setAlpha(0.4f);
        renderBanner();

        final String country = store.country();
        final String targetTz = store.timezone();
        final String targetLocale = store.locale();

        pool.execute(() -> {
            for (Map.Entry<CheckId, String> e : Checks.mobileSkips().entrySet()) {
                postResult(new CheckResult(e.getKey(), Verdict.SKIP, e.getValue()));
            }

            Checks.EgressOutcome eg = Checks.egress(country);
            postResult(eg.result);
            postResult(Checks.ipStability(eg.ip, store));

            ExecutorCompletionService<CheckResult> ecs = new ExecutorCompletionService<>(pool);
            int pending = 0;
            ecs.submit(() -> Checks.timezone(targetTz));
            pending++;
            ecs.submit(() -> Checks.locale(targetLocale));
            pending++;
            ecs.submit(Checks::ipv6);
            pending++;
            ecs.submit(Checks::clientLanguage);
            pending++;
            ecs.submit(Checks::ecosystem);
            pending++;

            if (!eg.ip.isEmpty()) {
                final String ip = eg.ip;
                ecs.submit(() -> {
                    String org = Checks.ipOrg(ip);
                    postResult(Checks.asn(org));
                    return Checks.purity(ip, org);
                });
                pending++;
            } else {
                postResult(new CheckResult(CheckId.ASN, Verdict.SKIP, "未获取到出口IP，无法查询 ASN"));
                postResult(new CheckResult(CheckId.IP_PURITY, Verdict.SKIP, "未获取到出口IP，无法评级"));
            }

            for (int i = 0; i < pending; i++) {
                try {
                    postResult(ecs.take().get());
                } catch (Exception ignored) {
                }
            }

            main.post(() -> {
                running = false;
                lastRun = System.currentTimeMillis();
                refreshButton.setEnabled(true);
                refreshButton.setAlpha(1f);
                renderBanner();
            });
        });
    }

    // ---------------- 设置与报告 ----------------

    private void openSettings() {
        final String[] items = {
                "目标国家/地区：" + store.country(),
                "重置固定出口基线",
                "复制文本报告"
        };
        new AlertDialog.Builder(this)
                .setTitle("设置")
                .setItems(items, (d, which) -> {
                    if (which == 0) {
                        chooseCountry();
                    } else if (which == 1) {
                        store.resetBaseline();
                        Toast.makeText(this, "固定出口基线已重置", Toast.LENGTH_SHORT).show();
                    } else {
                        copyReport();
                    }
                })
                .setNegativeButton("关闭", null)
                .show();
    }

    private void chooseCountry() {
        final String[] list = Store.COUNTRIES;
        int checked = 0;
        for (int i = 0; i < list.length; i++) {
            if (list[i].equals(store.country())) checked = i;
        }
        new AlertDialog.Builder(this)
                .setTitle("目标国家/地区")
                .setSingleChoiceItems(list, checked, (d, which) -> {
                    store.setCountry(list[which]);
                    d.dismiss();
                    renderBanner();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    private void copyReport() {
        StringBuilder sb = new StringBuilder();
        for (CheckId id : CheckId.values()) {
            CheckResult r = results.get(id);
            if (r == null) continue;
            if (sb.length() > 0) sb.append('\n');
            sb.append(r.line());
        }
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        cm.setPrimaryClip(ClipData.newPlainText("claude-checker-report", sb.toString()));
        Toast.makeText(this, "已复制文本报告", Toast.LENGTH_SHORT).show();
    }
}
