import SwiftUI
import UIKit

struct ContentView: View {
    @StateObject private var engine = CheckEngine()
    @StateObject private var tunnel = TunnelManager.shared
    @State private var showSettings = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 10) {
                    tunnelCard
                    banner

                    ForEach(engine.ordered) { item in
                        CheckRow(result: item)
                    }

                    footer
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .background(Color(uiColor: .systemGroupedBackground))
            .navigationTitle("环境检查器")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button {
                        engine.refresh()
                    } label: {
                        Label("重新检查", systemImage: "arrow.clockwise")
                    }
                    .disabled(engine.running)
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        showSettings = true
                    } label: {
                        Image(systemName: "gearshape")
                    }
                    .accessibilityLabel("设置")
                }
            }
            .sheet(isPresented: $showSettings) {
                SettingsView(engine: engine)
            }
            .task {
                await tunnel.reload()
                engine.startIfNeeded()
            }
            .onChange(of: tunnel.status) { _, newValue in
                if newValue == .connected || newValue == .disconnected {
                    engine.refresh()
                }
            }
            .onChange(of: showSettings) { _, presented in
                if !presented {
                    Task { await tunnel.reload() }
                }
            }
        }
    }

    // MARK: - 全栈隧道控制

    private var tunnelCard: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Image(systemName: tunnelIcon)
                    .foregroundStyle(tunnelColor)
                Text("全栈隧道")
                    .font(.subheadline.weight(.semibold))
                Spacer()
                Text(tunnel.statusText)
                    .font(.caption.weight(.medium))
                    .foregroundStyle(tunnelColor)
            }
            if let st = tunnel.extensionStatus {
                if st.state == "running" {
                    Text("sing-box \(st.version.isEmpty ? "" : st.version) · TUN \(st.tunUp ? "已建立" : "未建立") · 常驻守护 \(tunnel.onDemandEnabled ? "开" : "关")")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                } else if st.state == "failed", !st.error.isEmpty {
                    Text("扩展启动失败：\(st.error)")
                        .font(.caption)
                        .foregroundStyle(.red)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            if !tunnel.lastError.isEmpty {
                Text(tunnel.lastError)
                    .font(.caption)
                    .foregroundStyle(.red)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 10) {
                if tunnel.status == .connected || tunnel.status == .connecting || tunnel.status == .reasserting || tunnel.status == .disconnecting {
                    Button("关闭隧道") {
                        Task {
                            await tunnel.stop()
                            engine.refresh()
                        }
                    }
                    .buttonStyle(.bordered)
                } else {
                    Button("开启隧道") {
                        startTunnel()
                    }
                    .buttonStyle(.borderedProminent)
                }
                Spacer()
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(RoundedRectangle(cornerRadius: 14, style: .continuous)
            .fill(Color(uiColor: .secondarySystemGroupedBackground)))
    }

    private var tunnelIcon: String {
        switch tunnel.status {
        case .connected: return "lock.shield.fill"
        case .connecting, .reasserting, .disconnecting: return "lock.shield"
        default: return "lock.open"
        }
    }

    private var tunnelColor: Color {
        switch tunnel.status {
        case .connected: return .green
        case .connecting, .reasserting, .disconnecting: return .orange
        default: return .secondary
        }
    }

    private func startTunnel() {
        let build = ConfigBuilder.build(outboundJSON: Store.shared.outboundJSON)
        guard let json = build.json else {
            tunnel.lastError = build.error ?? "配置生成失败"
            return
        }
        Task {
            await tunnel.start(configContent: json)
            engine.refresh()
        }
    }

    private var banner: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                if engine.running {
                    ProgressView()
                    Text("检测中…")
                        .font(.headline)
                } else if engine.results.isEmpty {
                    Image(systemName: "circle.dashed")
                        .foregroundStyle(.secondary)
                    Text("尚未检测")
                        .font(.headline)
                } else {
                    Image(systemName: bannerIcon)
                        .foregroundStyle(bannerColor)
                        .font(.title3)
                    Text(bannerTitle)
                        .font(.headline)
                }
                Spacer()
                if let last = engine.lastRun {
                    Text(last.formatted(date: .omitted, time: .shortened))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
            if !engine.running && !engine.results.isEmpty {
                let c = engine.counts
                Text("通过 \(c.ok) · 注意 \(c.warn) · 未通过 \(c.fail) · 跳过 \(c.skip)")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Text("目标：\(engine.target.country) · \(engine.target.timezone) · \(engine.target.locale)")
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(RoundedRectangle(cornerRadius: 14, style: .continuous)
            .fill(Color(uiColor: .secondarySystemGroupedBackground)))
    }

    private var bannerTitle: String {
        switch engine.overall {
        case .ok: return "当前环境通过"
        case .warn: return "有项需要关注"
        case .fail: return "环境未通过"
        case .skip: return "尚未检测"
        }
    }

    private var bannerIcon: String {
        switch engine.overall {
        case .ok: return "checkmark.circle.fill"
        case .warn: return "exclamationmark.triangle.fill"
        case .fail: return "xmark.octagon.fill"
        case .skip: return "circle.dashed"
        }
    }

    private var bannerColor: Color {
        switch engine.overall {
        case .ok: return .green
        case .warn: return .orange
        case .fail: return .red
        case .skip: return .secondary
        }
    }

    private var footer: some View {
        VStack(spacing: 10) {
            if !engine.ordered.isEmpty {
                Button {
                    UIPasteboard.general.string = engine.reportText
                } label: {
                    Label("复制文本报告", systemImage: "doc.on.doc")
                        .font(.subheadline)
                }
                .padding(.top, 4)
            }
            Text("全栈形态：App 自带隧道与 sing-box 内核，16 项均为实测结论，不再固定跳过。隧道未开启时 7 项隧道相关检查按「未通过」报；时区/地区/语言的修改仍受系统限制，只能按提示到系统设置手动对齐。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
        }
        .padding(.top, 2)
    }
}
