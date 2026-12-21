import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.File;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.util.Collections;

public final class Sign {
    public static void main(String[] args) throws Exception {
        char[] pwd = System.getenv("DAY100_SIGN_PASS").toCharArray();
        KeyStore keys = KeyStore.getInstance(new File(args[0]), pwd);
        ApkSigner.SignerConfig config = new ApkSigner.SignerConfig.Builder("day100",
                (PrivateKey) keys.getKey("day100", pwd), Collections.singletonList(
                (X509Certificate) keys.getCertificate("day100"))).build();
        File apk = new File(args[2]);
        new ApkSigner.Builder(Collections.singletonList(config))
                .setMinSdkVersion(26).setV1SigningEnabled(false)
                .setV2SigningEnabled(true).setV3SigningEnabled(true).setV4SigningEnabled(false)
                .setInputApk(new File(args[1])).setOutputApk(apk).build().sign();
        ApkVerifier.Result result = new ApkVerifier.Builder(apk).setMinCheckedPlatformVersion(26)
                .build().verify();
        if (!result.isVerified() || !result.isVerifiedUsingV2Scheme() || !result.isVerifiedUsingV3Scheme()) {
            throw new IllegalStateException("Invalid APK signature " + result.getErrors());
        }
        System.out.println("APK v2/v3 signature verification succeeded");
    }
}
