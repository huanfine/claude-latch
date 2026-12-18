import SwiftUI

struct SettingsView: View {
    @ObservedObject var engine: CheckEngine
    @Environment(\.dismiss) private var dismiss

    @State private var country: String = Store.shared.target.country
    @State private var baselineIP: String? = Store.shared.baselineIP
    @State private var outboundJSON: String = Store.shared.outboundJSON
    @State private var savedNote = ""

    var body: some View {
        NavigationStack {
            Form {
                Section("代理节点（sing-box 出站 JSON）") {
                    TextEditor(text: $outboundJSON)
                        .font(.system(.caption, design: .monospaced))
                        .frame(minHeight: 150)
                        .autocorrectionDisabled()
                        .textInputAutocapitalization(.never)
                    Button("保存节点") {
                        Store.shared.outboundJSON = outboundJSON
                        savedNote = "已保存 · 重新「开启隧道」后生效"
                    }
                    if !savedNote.isEmpty {
                        Text(savedNote)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                    Text("只填一个 sing-box outbound 对象（vless / vmess / trojan / shadowsocks / hysteria2 等），不用带 tag。App 会套上 TUN、fake-ip DNS、经代理的加密 DoH 与 Claude 域名置顶规则。")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                    Text("示例：{\"type\":\"vless\",\"server\":\"example.com\",\"server_port\":443,\"uuid\":\"00000000-0000-0000-0000-000000000000\",\"tls\":{\"enabled\":true,\"server_name\":\"example.com\"}}")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .textSelection(.enabled)
                }

                Section("目标环境") {
                    Picker("国家/地区", selection: $country) {
                        ForEach(Store.countries, id: \.self) { code in
                            Text(code).tag(code)
                        }
                    }
                    LabeledContent("时区", value: Store.defaultTimezone(for: country))
                    LabeledContent("地区格式", value: Store.defaultLocale(for: country))
                }

                Section("固定出口基线") {
                    if let ip = baselineIP {
                        LabeledContent("已记录", value: ip)
                    } else {
                        Text("尚未记录：下一次检查会把当时出口记为基线")
                            .foregroundStyle(.secondary)
                    }
                    Button("重置基线", role: .destructive) {
                        Store.shared.resetBaseline()
                        baselineIP = nil
                    }
                }

                Section("说明") {
                    Text("全栈形态：隧道由本 App 的 PacketTunnel 扩展承载，内嵌 sing-box 内核。开启后系统流量（含 WebRTC 的 UDP 与 DNS）全量走隧道。")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                    Text("检查是严格的：时区/地区/系统语言与目标不符会判「未通过」；但这三项 iOS 不允许普通 App 修改，只能按 detail 提示到系统设置手动对齐。")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                    Text("iOS 沙盒不允许关闭其它 App：手机端「保镖」= onDemand 自动重连 + 隧道异常熔断，不是桌面那种杀 Claude 进程。")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("设置")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("完成") { dismiss() }
                }
            }
            .onChange(of: country) { _, newValue in
                let updated = Target(country: newValue,
                                     timezone: Store.defaultTimezone(for: newValue),
                                     locale: Store.defaultLocale(for: newValue))
                Store.shared.target = updated
                engine.target = updated
            }
            .onChange(of: outboundJSON) { _, newValue in
                // 及时落盘，避免用户没点「保存节点」就回首页开启隧道时用的还是旧节点。
                Store.shared.outboundJSON = newValue
            }
        }
    }
}
