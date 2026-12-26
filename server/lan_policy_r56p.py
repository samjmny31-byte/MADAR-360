"""Explicit IPv4 pilot endpoint and peer allowlist. No wildcard, public IP, or proxy trust."""
import ipaddress, re
from dataclasses import dataclass
PRIVATE=tuple(ipaddress.ip_network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
def private_ip(value):
    if not isinstance(value,str):raise ValueError('IPv4 literal required')
    ip=ipaddress.IPv4Address(value)
    if str(ip)!=value or not any(ip in net for net in PRIVATE):raise ValueError('RFC1918 IPv4 required')
    return value
@dataclass(frozen=True)
class LanPolicy:
    address:str
    clients:tuple
    def __post_init__(self):
        private_ip(self.address)
        if not isinstance(self.clients,tuple) or not 1<=len(self.clients)<=32 or len(set(self.clients))!=len(self.clients):raise ValueError('Specify 1-32 distinct exact client IP addresses')
        for ip in self.clients:private_ip(ip)
    def allows(self,ip):return ip in self.clients
