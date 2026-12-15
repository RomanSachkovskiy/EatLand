import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:eatland/public_api.dart';
import 'package:eatland_sdk/eatland_sdk.dart';
import 'package:flutter_test/flutter_test.dart';

class FixtureAdapter implements HttpClientAdapter {
  FixtureAdapter(
    this.status,
    this.body, {
    this.path = '/api/v1/auth/providers',
    this.etag,
  });

  final int status;
  final String body;
  final String path;
  final String? etag;

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    expect(options.uri.origin, 'https://api.example.test');
    expect(options.path, path);
    expect(options.followRedirects, isFalse);
    expect(
      options.headers.keys.any((key) => key.toLowerCase() == 'authorization'),
      isFalse,
    );
    return ResponseBody.fromString(
      body,
      status,
      headers: {
        if (etag case final tag?) 'etag': [tag],
        Headers.contentTypeHeader: [
          if (status >= 400) 'application/problem+json' else 'application/json',
        ],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

String _fixture(String name) =>
    File('../../contracts/1.0.0/$name').readAsStringSync();

String _decimalRoundTrip(String value) {
  final parts = value.split('.');
  final cents =
      BigInt.parse(parts[0]) * BigInt.from(100) + BigInt.parse(parts[1]);
  final digits = cents.toString();
  return '${digits.substring(0, digits.length - 2)}.${digits.substring(digits.length - 2)}';
}

void main() {
  final origin = Uri.parse('https://api.example.test');

  test(
    'generated provider model preserves unknown values and null reason',
    () async {
      final probe = PublicApiProbe(
        origin,
        adapter: FixtureAdapter(200, _fixture('auth-providers.json')),
      );
      final providers = (await probe.providers())!.providers;
      expect(providers.length, 2);
      expect(providers.every((provider) => !mayOfferSignIn(provider)), isTrue);
      expect(providers.last.provider, 'FUTURE_PROVIDER');
      expect(providers.last.availability, 'FUTURE_STATE');
      expect(providers.last.unavailableReason, isNull);
    },
  );

  test('redirect response cannot activate an API success state', () async {
    final probe = PublicApiProbe(
      origin,
      adapter: FixtureAdapter(302, '{"providers":[]}'),
    );
    expect(await probe.check(), BackendState.error);
  });

  test('unexpected body fails closed', () async {
    final probe = PublicApiProbe(
      origin,
      adapter: FixtureAdapter(200, '{"providers":"incompatible"}'),
    );
    expect(await probe.check(), BackendState.error);
  });

  test('Problem Details HTTP failures never report success', () async {
    final expected = <int, ApiFailure>{
      401: ApiFailure.session,
      403: ApiFailure.forbidden,
      404: ApiFailure.missing,
    };
    for (final entry in expected.entries) {
      final status = entry.key;
      final body =
          '{"type":"about:blank","title":"Synthetic failure","status":$status,'
          '"code":"SYNTHETIC","requestId":"00000000-0000-4000-8000-000000000001"}';
      final problem = EatLandSdk().serializers.deserializeWith(
        Problem.serializer,
        jsonDecode(body),
      );
      expect(problem?.code, 'SYNTHETIC');
      expect(problem?.status, status);
      final probe = PublicApiProbe(
        origin,
        adapter: FixtureAdapter(status, body),
      );
      expect(await probe.check(), BackendState.error);
      expect(publicFailure(status), entry.value);
    }
  });

  test('planning fixture preserves the revision and opaque ETag', () async {
    const id = '00000000-0000-4000-8000-000000000001';
    const etag = '"opaque-42/value"';
    final dio = Dio(BaseOptions(baseUrl: origin.origin, followRedirects: false))
      ..httpClientAdapter = FixtureAdapter(
        200,
        _fixture('planning-job.json'),
        path: '/api/v1/products/eatland/planning-jobs/$id',
        etag: etag,
      );
    addTearDown(dio.close);
    final api = EatLandSdk(dio: dio, interceptors: []).getDefaultApi();
    final response = await api.readPlanningJobStatus(id: id);
    final job = response.data!;
    expect(job.revision, 42);
    expect(planningState(job), 'UNKNOWN');
    expect(response.headers.value('etag'), etag);
  });

  test('synthetic decimal precision is exact', () {
    expect(_decimalRoundTrip('9007199254740993.01'), '9007199254740993.01');
  });
}
