from dataclasses import dataclass


@dataclass(frozen=True)
class NetworkComponent:
    name: str
    protocol: str  # "TCP" | "UDP" | "UDP/TCP"
    port: int
    osi_layer: str
    tcpip_layer: str
    note: str


@dataclass(frozen=True)
class NetworkFlow:
    name: str
    src_host: str
    dst_host: str
    port: int
    protocol: str
    direction: str


LOOPBACK_IP = "127.0.0.1"
LOOPBACK_IPV6 = "::1"
HTTPS_API_PORT = 8443
DNS_PROXY_PORT = 53
IPC_PORT = 17321
DOH_UPSTREAM_HOST = "94.140.14.14"
DOH_UPSTREAM_PORT = 443

COMP_HTTPS_API = NetworkComponent(
    name="Server REST API",
    protocol="TCP",
    port=HTTPS_API_PORT,
    osi_layer="Application (7) / Presentation TLS 1.2+ (6)",
    tcpip_layer="Application",
    note=(
        "FastAPI/Uvicorn over TLS 1.2+ "
        "(/auth, /enroll, /policy, /events, /reports, /audit, /requests)"
    ),
)
COMP_WEBSOCKET = NetworkComponent(
    name="WebSocket lệnh khẩn",
    protocol="TCP",
    port=HTTPS_API_PORT,
    osi_layer="Application (7), nâng cấp HTTP -> RFC 6455",
    tcpip_layer="Application",
    note="wss://.../commands/ws/{device_id}",
)
COMP_DNS_PROXY = NetworkComponent(
    name="DNS Proxy (loopback)",
    protocol="UDP/TCP",
    port=DNS_PROXY_PORT,
    osi_layer="Application (7) trên Transport UDP (tự parse RFC 1035)",
    tcpip_layer="Application",
    note="127.0.0.1:53 (và [::1]:53) — UDP mặc định, TCP fallback khi truncated",
)
COMP_IPC = NetworkComponent(
    name="IPC Tray <-> Service",
    protocol="TCP",
    port=IPC_PORT,
    osi_layer="Application (7) — HTTP loopback có X-IPC-Token",
    tcpip_layer="Application",
    note="127.0.0.1:17321 — chỉ loopback",
)

ALL_COMPONENTS = [COMP_HTTPS_API, COMP_WEBSOCKET, COMP_DNS_PROXY, COMP_IPC]

FLOW_BROWSER_TO_DNS = NetworkFlow(
    name="Browser/App -> DNS Proxy",
    src_host=LOOPBACK_IP,
    dst_host=LOOPBACK_IP,
    port=DNS_PROXY_PORT,
    protocol="UDP/TCP",
    direction="Loopback outbound -> 127.0.0.1:53",
)
FLOW_DNS_TO_UPSTREAM = NetworkFlow(
    name="DNS Proxy -> DoH / Upstream Resolver",
    src_host="<AgentIP>",
    dst_host=DOH_UPSTREAM_HOST,
    port=DOH_UPSTREAM_PORT,
    protocol="TCP (TLS 1.2+) / Lab UDP :53",
    direction="Outbound",
)
FLOW_AGENT_TO_REST = NetworkFlow(
    name="Agent Service -> Server REST API",
    src_host="<AgentIP>",
    dst_host="<ServerIP>",
    port=HTTPS_API_PORT,
    protocol="TCP (TLS 1.2+)",
    direction="Outbound Request/Response",
)
FLOW_AGENT_WEBSOCKET = NetworkFlow(
    name="Agent Service <-> Server WebSocket",
    src_host="<AgentIP>",
    dst_host="<ServerIP>",
    port=HTTPS_API_PORT,
    protocol="TCP (TLS 1.2+ RFC 6455)",
    direction="Bidirectional Persistent",
)
FLOW_TRAY_TO_IPC = NetworkFlow(
    name="Tray App <-> Agent Service IPC",
    src_host=LOOPBACK_IP,
    dst_host=LOOPBACK_IP,
    port=IPC_PORT,
    protocol="TCP (HTTP + X-IPC-Token)",
    direction="Loopback Bidirectional",
)

ALL_FLOWS = [
    FLOW_BROWSER_TO_DNS,
    FLOW_DNS_TO_UPSTREAM,
    FLOW_AGENT_TO_REST,
    FLOW_AGENT_WEBSOCKET,
    FLOW_TRAY_TO_IPC,
]
