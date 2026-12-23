package eatland.client;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.SecureRandom;
import java.util.Arrays;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class GuestKey {
    private static final String PROVIDER = "AndroidKeyStore";
    private final String alias;
    private final AtomicFile envelope;

    GuestKey(File directory) {
        alias = "eatland.guest.v1." + directory.getName();
        envelope = new AtomicFile(new File(directory, "wrapped.v1"));
    }

    private KeyStore store() throws Exception {
        KeyStore keys = KeyStore.getInstance(PROVIDER);
        keys.load(null);
        return keys;
    }

    byte[] load(boolean create) throws Exception {
        KeyStore keys = store();
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        byte[] aad = alias.getBytes(StandardCharsets.UTF_8);
        if (!create) {
            byte[] data = envelope.readFully();
            if (data.length != 12 + 32 + 16 || !keys.containsAlias(alias)) {
                throw new MainActivity.Failure("key");
            }
            cipher.init(Cipher.DECRYPT_MODE, keys.getKey(alias, null),
                    new GCMParameterSpec(128, data, 0, 12));
            cipher.updateAAD(aad);
            return cipher.doFinal(data, 12, data.length - 12);
        }
        if (keys.containsAlias(alias)) throw new MainActivity.Failure("key");
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, PROVIDER);
        generator.init(new KeyGenParameterSpec.Builder(alias,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build());
        SecretKey wrappingKey = generator.generateKey();
        cipher.init(Cipher.ENCRYPT_MODE, wrappingKey);
        cipher.updateAAD(aad);
        if (cipher.getIV().length != 12) throw new MainActivity.Failure("key");
        byte[] secret = new byte[32];
        new SecureRandom().nextBytes(secret);
        try {
            byte[] encrypted = cipher.doFinal(secret);
            FileOutputStream out = envelope.startWrite();
            try {
                out.write(cipher.getIV());
                out.write(encrypted);
                envelope.finishWrite(out);
            } catch (Exception failure) {
                envelope.failWrite(out);
                throw failure;
            }
            return secret;
        } catch (Exception failure) {
            Arrays.fill(secret, (byte) 0);
            throw failure;
        }
    }

    void delete() throws Exception {
        KeyStore keys = store();
        if (keys.containsAlias(alias)) keys.deleteEntry(alias);
    }
}
