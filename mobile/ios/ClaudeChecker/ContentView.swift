import SwiftUI
import UIKit

struct ContentView: View {
    @StateObject private var engine = CheckEngine()
    @State private var showSettings = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 10) {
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
                engine.startIfNeeded()
            }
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
            Text("只读监测：本 App 只做探测，不修改任何系统设置。跳过项在手机端不可验证，不代表通过。")
                .font(.caption)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
        }
        .padding(.top, 2)
    }
}
