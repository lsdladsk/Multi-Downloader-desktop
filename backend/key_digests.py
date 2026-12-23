"""授权密钥摘要表（不含明文密钥）。

算法：SHA-256(明文密钥 + KEY_SALT)
明文密钥只由作者本地保管；新增/更换密钥时，用上述算法生成摘要替换本表对应月份。
"""

KEY_SALT = 'salt'

KEY_DIGESTS = {
    '01': '168762832e405af51ca1685bae8a79e75782c5431c226a1300fe23eb104f8676',
    '02': '8a4e046cebf1e9c037e5efe6917e3c84ddb6abe6e31400fe350f0bfa7572759f',
    '03': '1084e48b94b6e19bdc9562a697b0ad2fe3d943e33cc187122f358737665b7c44',
    '04': '8a4e046cebf1e9c037e5efe6917e3c84ddb6abe6e31400fe350f0bfa7572759f',
    '05': 'ffd0133d4f52f04554ca3ba16229b70e4d37e3ae947c6457563064496183d3be',
    '06': 'ba2d6d8fc009920794660b4c71d7d567aafb8d53aefc8aa0afd4444e1a43bf3a',
    '07': '11f8d636c235fb0727b013e059a37336f4f0e98c272ba0ea5ac24faf48b72f58',
    '08': 'b488b0762a2a55c3aecf3657c2ab53569c324c91963586ac24c8df8fd3ebbd23',
    '09': '9880124cda2499f84600f1413aa6524bf5fc342cdb2e6287e20a71eae0947959',
    '10': '853e950ce38b053125d75c489d8d55d60ef2129e86a9d40d4581160945a685b0',
    '11': '8a4e046cebf1e9c037e5efe6917e3c84ddb6abe6e31400fe350f0bfa7572759f',
    '12': '177db65034e62f7251e2353a2b78efe975f85b54b75bccd4713fc0afffdc855b',
}


def digest_key(text):
    """把用户输入的明文密钥转成摘要，用于与 KEY_DIGESTS 比对。"""
    import hashlib
    return hashlib.sha256((str(text or '') + KEY_SALT).encode('utf-8')).hexdigest()
