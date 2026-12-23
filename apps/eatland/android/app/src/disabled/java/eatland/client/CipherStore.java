package eatland.client;

import android.content.Context;

import io.flutter.plugin.common.MethodCall;

// No SQL engine or plaintext fallback in builds without the candidate.
final class CipherStore implements MainActivity.Store {
    @Override public Object execute(Context context, MethodCall call) throws MainActivity.Failure {
        throw new MainActivity.Failure("unavailable");
    }
}
