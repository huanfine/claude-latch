import Foundation
import Libbox
import Network
import NetworkExtension

/// 扩展进程内的 Libbox 平台桥接：把 Libbox 需要的 TUN、网络接口、DNS 刷新等能力接到 Network Extension 上。
/// 骨架移植自 sing-box-for-apple（GPL-3.0-or-later）的 ExtensionPlatformInterface，删去 macOS/tvOS 分支与通知等本项目用不到的能力。
final class PlatformInterface: NSObject, LibboxPlatformInterfaceProtocol, LibboxCommandServerHandlerProtocol {
    private weak var tunnel: NEPacketTunnelProvider?
    private var networkSettings: NEPacketTunnelNetworkSettings?
    private var nwMonitor: Network.NWPathMonitor?

    /// openTun 成功拿到 fd 并设置完隧道设置后置 true，供状态文件上报「TUN 是否真的建立」。
    private(set) var tunUp = false

    init(_ tunnel: NEPacketTunnelProvider) {
        self.tunnel = tunnel
    }

    // MARK: - TUN

    func openTun(_ options: LibboxTunOptionsProtocol?, ret0_: UnsafeMutablePointer<Int32>?) throws {
        guard let options, let ret0_ else {
            throw NSError(domain: "PlatformInterface", code: 0, userInfo: [NSLocalizedDescriptionKey: "Nil options or return pointer"])
        }
        let settings = NEPacketTunnelNetworkSettings(tunnelRemoteAddress: "127.0.0.1")

        if options.getAutoRoute() {
            settings.mtu = NSNumber(value: options.getMTU())

            let dnsServer = try options.getDNSServerAddress()
            settings.dnsSettings = NEDNSSettings(servers: [dnsServer.value])

            var ipv4Address: [String] = []
            var ipv4Mask: [String] = []
            if let it = options.getInet4Address() {
                while it.hasNext() {
                    let prefix = it.next()!
                    ipv4Address.append(prefix.address())
                    ipv4Mask.append(prefix.mask())
                }
            }
            let ipv4Settings = NEIPv4Settings(addresses: ipv4Address, subnetMasks: ipv4Mask)
            var ipv4Routes: [NEIPv4Route] = []
            var ipv4ExcludeRoutes: [NEIPv4Route] = []
            if let it = options.getInet4RouteAddress(), it.hasNext() {
                while it.hasNext() {
                    let prefix = it.next()!
                    ipv4Routes.append(NEIPv4Route(destinationAddress: prefix.address(), subnetMask: prefix.mask()))
                }
            } else {
                ipv4Routes.append(NEIPv4Route.default())
            }
            if let it = options.getInet4RouteExcludeAddress() {
                while it.hasNext() {
                    let prefix = it.next()!
                    ipv4ExcludeRoutes.append(NEIPv4Route(destinationAddress: prefix.address(), subnetMask: prefix.mask()))
                }
            }
            ipv4Settings.includedRoutes = ipv4Routes
            ipv4Settings.excludedRoutes = ipv4ExcludeRoutes
            settings.ipv4Settings = ipv4Settings

            var ipv6Address: [String] = []
            var ipv6Prefixes: [NSNumber] = []
            if let it = options.getInet6Address() {
                while it.hasNext() {
                    let prefix = it.next()!
                    ipv6Address.append(prefix.address())
                    ipv6Prefixes.append(NSNumber(value: prefix.prefix()))
                }
            }
            if !ipv6Address.isEmpty {
                let ipv6Settings = NEIPv6Settings(addresses: ipv6Address, networkPrefixLengths: ipv6Prefixes)
                var ipv6Routes: [NEIPv6Route] = []
                var ipv6ExcludeRoutes: [NEIPv6Route] = []
                if let it = options.getInet6RouteAddress(), it.hasNext() {
                    while it.hasNext() {
                        let prefix = it.next()!
                        ipv6Routes.append(NEIPv6Route(destinationAddress: prefix.address(),
                                                      networkPrefixLength: NSNumber(value: prefix.prefix())))
                    }
                } else {
                    ipv6Routes.append(NEIPv6Route.default())
                }
                if let it = options.getInet6RouteExcludeAddress() {
                    while it.hasNext() {
                        let prefix = it.next()!
                        ipv6ExcludeRoutes.append(NEIPv6Route(destinationAddress: prefix.address(),
                                                             networkPrefixLength: NSNumber(value: prefix.prefix())))
                    }
                }
                ipv6Settings.includedRoutes = ipv6Routes
                ipv6Settings.excludedRoutes = ipv6ExcludeRoutes
                settings.ipv6Settings = ipv6Settings
            }

            let hasDefaultRoute = ipv4Routes.contains(where: {
                $0.destinationAddress == "0.0.0.0" && $0.destinationSubnetMask == "0.0.0.0"
            })
            if !hasDefaultRoute {
                let dns = NEDNSSettings(servers: [dnsServer.value])
                dns.matchDomains = [""]
                dns.matchDomainsNoSearch = true
                settings.dnsSettings = dns
            }
        }

        if options.isHTTPProxyEnabled() {
            let proxySettings = NEProxySettings()
            let proxyServer = NEProxyServer(address: options.getHTTPProxyServer(), port: Int(options.getHTTPProxyServerPort()))
            proxySettings.httpServer = proxyServer
            proxySettings.httpsServer = proxyServer
            proxySettings.httpEnabled = true
            proxySettings.httpsEnabled = true
            var bypassDomains: [String] = []
            if let it = options.getHTTPProxyBypassDomain() {
                while it.hasNext() { bypassDomains.append(it.next()) }
            }
            if !bypassDomains.isEmpty { proxySettings.exceptionList = bypassDomains }
            var matchDomains: [String] = []
            if let it = options.getHTTPProxyMatchDomain() {
                while it.hasNext() { matchDomains.append(it.next()) }
            }
            if !matchDomains.isEmpty { proxySettings.matchDomains = matchDomains }
            settings.proxySettings = proxySettings
        }

        networkSettings = settings
        try setTunnelSettings(settings)

        if let tunFd = tunnel?.packetFlow.value(forKeyPath: "socket.fileDescriptor") as? Int32 {
            ret0_.pointee = tunFd
            tunUp = true
            return
        }
        let tunFdFromLoop = LibboxGetTunnelFileDescriptor()
        if tunFdFromLoop != -1 {
            ret0_.pointee = tunFdFromLoop
            tunUp = true
            return
        }
        throw NSError(domain: "PlatformInterface", code: 0, userInfo: [NSLocalizedDescriptionKey: "Missing tunnel file descriptor"])
    }

    private func setTunnelSettings(_ settings: NEPacketTunnelNetworkSettings?) throws {
        guard let tunnel else {
            throw NSError(domain: "PlatformInterface", code: 0, userInfo: [NSLocalizedDescriptionKey: "Tunnel released"])
        }
        let semaphore = DispatchSemaphore(value: 0)
        var failure: Error?
        tunnel.setTunnelNetworkSettings(settings) { error in
            failure = error
            semaphore.signal()
        }
        semaphore.wait()
        if let failure { throw failure }
    }

    func usePlatformAutoDetectControl() -> Bool { false }

    func autoDetectControl(_: Int32) throws {}

    func useProcFS() -> Bool { false }

    func findConnectionOwner(_ ipProtocol: Int32, sourceAddress: String?, sourcePort: Int32,
                             destinationAddress: String?, destinationPort: Int32) throws -> LibboxConnectionOwner {
        throw NSError(domain: "PlatformInterface", code: 0, userInfo: [NSLocalizedDescriptionKey: "Not implemented"])
    }

    // MARK: - 默认接口监视（NWPathMonitor）

    func startDefaultInterfaceMonitor(_ listener: LibboxInterfaceUpdateListenerProtocol?) throws {
        guard let listener else { return }
        let monitor = Network.NWPathMonitor()
        nwMonitor = monitor
        let semaphore = DispatchSemaphore(value: 0)
        monitor.pathUpdateHandler = { path in
            self.onUpdateDefaultInterface(listener, path)
            semaphore.signal()
            monitor.pathUpdateHandler = { path in
                self.onUpdateDefaultInterface(listener, path)
            }
        }
        monitor.start(queue: DispatchQueue.global())
        semaphore.wait()
    }

    private func onUpdateDefaultInterface(_ listener: LibboxInterfaceUpdateListenerProtocol, _ path: Network.NWPath) {
        guard path.status != .unsatisfied, let defaultInterface = path.availableInterfaces.first else {
            listener.updateDefaultInterface("", interfaceIndex: -1, isExpensive: false, isConstrained: false)
            return
        }
        listener.updateDefaultInterface(defaultInterface.name, interfaceIndex: Int32(defaultInterface.index),
                                        isExpensive: path.isExpensive, isConstrained: path.isConstrained)
    }

    func closeDefaultInterfaceMonitor(_: LibboxInterfaceUpdateListenerProtocol?) throws {
        nwMonitor?.cancel()
        nwMonitor = nil
    }

    func getInterfaces() throws -> LibboxNetworkInterfaceIteratorProtocol {
        guard let nwMonitor else {
            throw NSError(domain: "PlatformInterface", code: 0, userInfo: [NSLocalizedDescriptionKey: "NWMonitor not started"])
        }
        let path = nwMonitor.currentPath
        if path.status == .unsatisfied { return NetworkInterfaceIterator([]) }
        var interfaces: [LibboxNetworkInterface] = []
        for it in path.availableInterfaces {
            let interface = LibboxNetworkInterface()
            interface.name = it.name
            interface.index = Int32(it.index)
            switch it.type {
            case .wifi: interface.type = LibboxInterfaceTypeWIFI
            case .cellular: interface.type = LibboxInterfaceTypeCellular
            case .wiredEthernet: interface.type = LibboxInterfaceTypeEthernet
            default: interface.type = LibboxInterfaceTypeOther
            }
            interfaces.append(interface)
        }
        return NetworkInterfaceIterator(interfaces)
    }

    private final class NetworkInterfaceIterator: NSObject, LibboxNetworkInterfaceIteratorProtocol {
        private var iterator: IndexingIterator<[LibboxNetworkInterface]>
        private var nextValue: LibboxNetworkInterface?

        init(_ array: [LibboxNetworkInterface]) {
            iterator = array.makeIterator()
        }

        func hasNext() -> Bool {
            nextValue = iterator.next()
            return nextValue != nil
        }

        func next() -> LibboxNetworkInterface? { nextValue }
    }

    func underNetworkExtension() -> Bool { true }

    /// 与主 App 配置的 NETunnelProviderProtocol.includeAllNetworks 保持一致（全量进隧道）。
    func includeAllNetworks() -> Bool { true }

    func clearDNSCache() {
        guard let networkSettings else { return }
        let semaphore = DispatchSemaphore(value: 0)
        tunnel?.reasserting = true
        tunnel?.setTunnelNetworkSettings(nil) { _ in semaphore.signal() }
        semaphore.wait()
        tunnel?.setTunnelNetworkSettings(networkSettings) { _ in semaphore.signal() }
        semaphore.wait()
        tunnel?.reasserting = false
    }

    func readWIFIState() -> LibboxWIFIState? { nil }

    func writeLog(_ message: String?) {
        guard let message else { return }
        ExtensionLog.append(message)
    }

    func writeDebugMessage(_ message: String?) {
        guard let message else { return }
        ExtensionLog.append(message)
    }

    func serviceStop() throws {}
    func serviceReload() throws {}

    func getSystemProxyStatus() throws -> LibboxSystemProxyStatus {
        LibboxSystemProxyStatus()
    }

    func setSystemProxyEnabled(_: Bool) throws {}

    func send(_: LibboxNotification?) throws {}

    func localDNSTransport() -> (any LibboxLocalDNSTransportProtocol)? { nil }

    func systemCertificates() -> (any LibboxStringIteratorProtocol)? { nil }

    func reset() {
        networkSettings = nil
        nwMonitor?.cancel()
        nwMonitor = nil
        tunUp = false
    }
}
