package eatland.client;

import android.content.Context;

import java.io.File;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import io.flutter.embedding.android.FlutterActivity;
import io.flutter.embedding.engine.FlutterEngine;
import io.flutter.plugin.common.MethodCall;
import io.flutter.plugin.common.MethodChannel;

public final class MainActivity extends FlutterActivity {
    // All engines in this process share one writer, including across recreation.
    private static final ExecutorService SERIAL = Executors.newSingleThreadExecutor();
    private MethodChannel channel;

    interface Store {
        Object execute(Context context, MethodCall call) throws Exception;
    }

    static final class Failure extends Exception {
        final String code;

        Failure(String code) {
            this.code = code;
        }
    }

    @Override public void configureFlutterEngine(FlutterEngine engine) {
        super.configureFlutterEngine(engine);
        Context context = getApplicationContext();
        channel = new MethodChannel(engine.getDartExecutor().getBinaryMessenger(), "eatland/local/v1");
        channel.setMethodCallHandler((call, result) -> SERIAL.execute(() -> {
            try {
                if (call.method.equals("close")) {
                    // Each native operation closes its own handle before returning.
                    result.success(null);
                    return;
                }
                if (call.method.equals("delete")) {
                    erase(context, call.argument("guest"));
                    result.success(null);
                    return;
                }
                result.success(new CipherStore().execute(context, call));
            } catch (LinkageError unavailable) {
                result.error("unavailable", null, null);
            } catch (Failure failure) {
                result.error(failure.code, null, null);
            } catch (Exception failure) {
                result.error("io", null, null);
            }
        }));
    }

    // Reset remains available even when native driver loading fails.
    private static void erase(Context context, String expected) throws Exception {
        File root = new File(context.getNoBackupFilesDir(), "guest");
        if (!root.exists()) return;
        File[] scopes = root.listFiles();
        if (scopes == null) throw new Failure("io");
        if (expected != null && (scopes.length != 1 || !expected.equals(scopes[0].getName()))) {
            throw new Failure("conflict");
        }
        for (File scope : scopes) {
            new GuestKey(scope).delete();
            File[] files = scope.listFiles();
            if (files == null) throw new Failure("io");
            for (File file : files) {
                if (!file.delete()) throw new Failure("io");
            }
            if (!scope.delete()) throw new Failure("io");
        }
    }

    @Override public void cleanUpFlutterEngine(FlutterEngine engine) {
        if (channel != null) channel.setMethodCallHandler(null);
        super.cleanUpFlutterEngine(engine);
    }
}
