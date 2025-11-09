import socket, ssl

host = "www.googleapis.com"
print("Trying TLS connect to:", host)
try:
    s = socket.create_connection((host, 443), timeout=10)
    ctx = ssl.create_default_context()
    ss = ctx.wrap_socket(s, server_hostname=host)
    print("TLS OK. Protocol:", ss.version())
    ss.close()
except Exception as e:
    print("CONNECT ERROR:", e)