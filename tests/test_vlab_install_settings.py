"""운영 > 플랫폼 설정 > 설치 정보: the install's address, ports and bundled domain (GET /api/vlab/admin/install)."""


def test_install_values_come_from_the_install_env(api, seed, monkeypatch):
    admin = api.as_user(seed.user('root', role='admin'))
    alice = api.as_user(seed.user('alice', role='user'))
    assert alice.get('/api/vlab/admin/install').status_code == 403
    for k, v in {'VLAB_HOSTNAME': 'desk.lab.example', 'VLAB_HTTPS_PORT': '8443', 'VLAB_HTTP_PORT': '8080',
                 'VLAB_WARPGATE': '1', 'VLAB_WARPGATE_URL': 'https://desk.lab.example:9888',
                 'VLAB_WARPGATE_RDP_PORT': '13389', 'VLAB_DIRECTORY': '1', 'VLAB_DIRECTORY_REALM': 'Corp.Lab',
                 'VLAB_DIRECTORY_DOMAIN': 'corp', 'VLAB_DIRECTORY_IP': '10.0.0.5', 'VLAB_PUBLIC_URL': '',
                 'VLAB_LOGON_CRL_URL': ''}.items():
        monkeypatch.setenv(k, v)
    b = admin.get('/api/vlab/admin/install').get_json()
    assert b['url'] == 'https://desk.lab.example:8443'
    assert b['ports'] == {'https': 8443, 'http': 8080}
    assert b['warpgate'] == {'on': True, 'http': 9888, 'rdp': 13389, 'ssh': 2222, 'vnc': 5900}
    assert b['directory'] == {'on': True, 'realm': 'corp.lab', 'domain': 'CORP', 'fqdn': 'dc1.corp.lab', 'ip': '10.0.0.5'}
    assert b['crl_url'] == 'http://desk.lab.example:8080/pki/moavi-logon.crl'


def test_the_ntp_servers_show_what_time_sync_uses(api, seed, monkeypatch):
    from pegaprox.vlab import ntp
    admin = api.as_user(seed.user('root', role='admin'))
    monkeypatch.setenv('VLAB_NTP_SERVERS', 'ntp.lab.example')
    assert admin.get('/api/vlab/admin/install').get_json()['ntp_servers'] == ['ntp.lab.example']
    ntp.save(['10.0.0.1'])
    assert admin.get('/api/vlab/admin/install').get_json()['ntp_servers'] == ['10.0.0.1']


def test_defaults_and_bad_values(api, seed, monkeypatch):
    admin = api.as_user(seed.user('root', role='admin'))
    for k in ('VLAB_HOSTNAME', 'VLAB_WARPGATE', 'VLAB_WARPGATE_URL', 'VLAB_DIRECTORY', 'VLAB_DIRECTORY_REALM'):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv('VLAB_HTTPS_PORT', 'abc')
    monkeypatch.setenv('VLAB_HTTP_PORT', '99999')
    b = admin.get('/api/vlab/admin/install').get_json()
    assert b['url'] == 'https://vlab.local' and b['ports'] == {'https': 443, 'http': 80}
    assert b['warpgate']['on'] is False and b['directory']['realm'] == 'moavi.lan'
