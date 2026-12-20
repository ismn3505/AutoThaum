"""Сборка APK без Android Studio: aapt2 + r8 + apksig (Maven Google) и открытая библиотека android.jar.
python android/build.py <папка с инструментами>   ->   dist/AutoThaum.apk"""
import glob, os, secrets, shutil, struct, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
T = os.path.abspath(sys.argv[1])
B = os.path.join(T, "out")
KEY = os.path.join(HERE, "autothaum.p12")          # ключ подписи: нужен, чтобы новые версии ставились поверх старых
PW = os.path.join(HERE, "autothaum.p12.txt")
JDK = r"C:\Program Files\Java\jdk-21.0.12"
j = lambda *p: os.path.join(*p)


def run(*a, **k):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, encoding="utf-8", errors="replace", **k)
    if r.returncode:
        sys.exit("ОШИБКА %s\n%s\n%s" % (os.path.basename(str(a[0])), r.stdout[-3000:], r.stderr[-3000:]))
    return r.stdout


shutil.rmtree(B, ignore_errors=True)
os.makedirs(j(B, "cls"))
jar = j(T, "android.jar")
aapt = j(T, "aapt2.exe")
if not os.path.exists(aapt):
    with zipfile.ZipFile(j(T, "aapt2.jar")) as z, open(aapt, "wb") as f:
        f.write(z.read("aapt2.exe"))
run(aapt, "compile", "--dir", j(HERE, "res"), "-o", j(B, "res.zip"))
run(aapt, "link", "-I", jar, "--manifest", j(HERE, "AndroidManifest.xml"), "-o", j(B, "base.apk"), j(B, "res.zip"))
run("javac", "-encoding", "UTF-8", "-source", "8", "-target", "8", "-Xlint:-options", "-cp", jar, "-d", j(B, "cls"), *glob.glob(j(HERE, "java", "ru", "autothaum", "*.java")))
run("java", "-cp", j(T, "r8.jar"), "com.android.tools.r8.D8", "--release", "--min-api", "24", "--lib", jar, "--lib", JDK, "--output", B, *glob.glob(j(B, "cls", "ru", "autothaum", "*.class")))

with zipfile.ZipFile(j(B, "base.apk")) as src, zipfile.ZipFile(j(B, "raw.apk"), "w") as out:
    def put(name, data, store):
        zi = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED
        if store:                                    # несжатые файлы должны начинаться с адреса, кратного 4
            off = out.fp.tell() + 30 + len(name.encode())
            pad = (4 - (off + 6) % 4) % 4
            zi.extra = struct.pack("<HHH", 0xD935, 2 + pad, 4) + b"\0" * pad
        out.writestr(zi, data)

    for n in src.namelist():
        put(n, src.read(n), n == "resources.arsc" or n.endswith(".png"))
    put("classes.dex", open(j(B, "classes.dex"), "rb").read(), False)
    www = j(HERE, "www")
    for d, ds, fs in os.walk(www):
        ds[:] = [x for x in ds if not x.startswith("_")]       # временные файлы проверки
        for f in sorted(fs):
            p = j(d, f)
            put("assets/" + os.path.relpath(p, www).replace("\\", "/"), open(p, "rb").read(), f.endswith(".png"))

if not os.path.exists(KEY):
    open(PW, "w").write(secrets.token_hex(12))
    run(j(JDK, "bin", "keytool"), "-genkeypair", "-keystore", KEY, "-storetype", "PKCS12", "-storepass", open(PW).read(), "-alias", "a", "-keyalg", "RSA", "-keysize", "2048", "-validity", "15000", "-dname", "CN=AutoThaum")
open(j(B, "Sign.java"), "w").write('''
import com.android.apksig.*; import java.io.*; import java.security.*; import java.security.cert.X509Certificate; import java.util.*;
public class Sign { public static void main(String[] a) throws Exception {
  char[] pw = new String(java.nio.file.Files.readAllBytes(new File(a[1]).toPath())).trim().toCharArray();
  KeyStore k = KeyStore.getInstance("PKCS12"); try (InputStream i = new FileInputStream(a[0])) { k.load(i, pw); }
  ApkSigner.SignerConfig c = new ApkSigner.SignerConfig.Builder("a", (PrivateKey) k.getKey("a", pw), Collections.singletonList((X509Certificate) k.getCertificate("a"))).build();
  new ApkSigner.Builder(Collections.singletonList(c)).setInputApk(new File(a[2])).setOutputApk(new File(a[3])).setMinSdkVersion(24).build().sign();
  ApkVerifier.Result r = new ApkVerifier.Builder(new File(a[3])).setMinCheckedPlatformVersion(24).build().verify();
  System.out.println("подпись верна: " + r.isVerified() + ", v2: " + r.isVerifiedUsingV2Scheme() + ", v3: " + r.isVerifiedUsingV3Scheme() + " " + r.getErrors());
  if (!r.isVerified()) System.exit(1); } }''')
apk = j(ROOT, "dist", "AutoThaum.apk")
print(run("java", "-Dstdout.encoding=UTF-8", "-Dfile.encoding=UTF-8", "-cp", j(T, "apksig.jar"), j(B, "Sign.java"), KEY, PW, j(B, "raw.apk"), apk).strip())
with zipfile.ZipFile(apk) as z:
    bad = []
    for i in z.infolist():
        if i.compress_type == 0:
            with open(apk, "rb") as f:
                f.seek(i.header_offset + 26)
                a, b = struct.unpack("<HH", f.read(4))
            if (i.header_offset + 30 + a + b) % 4:
                bad.append(i.filename)
    print("файлов:", len(z.namelist()), "| не выровнено:", bad, "| проверка архива:", z.testzip())
print(run(aapt, "dump", "badging", apk))
print(os.path.getsize(apk) // 1024, "КБ")
