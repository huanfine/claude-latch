package com.huanfine.claudechecker;

/** 与桌面版 CHECK_SPECS 对齐的 16 个稳定检查 ID（顺序即展示顺序）。 */
public enum CheckId {
    PROXY_CORE("proxy_core", "代理内核", true),
    TUN("tun", "TUN网卡", true),
    EGRESS_IP("egress_ip", "出口IP", true),
    IP_STABILITY("ip_stability", "IP一致", false),
    TIMEZONE("timezone", "时区", true),
    LOCALE("locale", "地区", true),
    IPV6("ipv6", "IPv6", true),
    DNS("dns", "DNS", false),
    WEBRTC("webrtc", "WebRTC", false),
    BODYGUARD("bodyguard", "保镖", true),
    RULES("rules", "规则置顶", true),
    CLIENT_LANGUAGE("client_language", "客户端语言", false),
    ASN("asn", "ASN属性", false),
    IP_PURITY("ip_purity", "IP纯净度", false),
    ECOSYSTEM("ecosystem", "生态可达性", false),
    DNS_LEAK("dns_leak", "DNS泄露", false);

    public final String raw;
    public final String title;
    public final boolean critical;

    CheckId(String raw, String title, boolean critical) {
        this.raw = raw;
        this.title = title;
        this.critical = critical;
    }
}
