import SwiftUI

struct SettingsView: View {
    @ObservedObject var engine: CheckEngine
    @Environment(\.dismiss) private var dismiss

    @State private var country: String = Store.shared.target.country
    @State private var baselineIP: String? = Store.shared.baselineIP

    var body: some View {
        NavigationStack {
            Form {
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
                    Text("只读监测：本 App 只做探测，不修改系统设置。目标环境三件套只用于比对，修改时区/地区需到系统设置手动完成。")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                    Text("手机端不可验证的检查项会显示「跳过」并写明原因，不计为通过。")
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
        }
    }
}
