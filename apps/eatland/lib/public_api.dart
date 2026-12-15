import 'package:dio/dio.dart';
import 'package:eatland_sdk/eatland_sdk.dart';

Uri? publicOrigin(String value) {
  final uri = Uri.tryParse(value);
  if (uri == null ||
      uri.scheme != 'https' ||
      uri.host.isEmpty ||
      uri.authority.contains('@') ||
      uri.hasQuery ||
      uri.hasFragment ||
      (uri.path.isNotEmpty && uri.path != '/')) {
    return null;
  }
  return Uri.parse(uri.origin);
}

enum BackendState { unavailable, error, available, synthetic }

abstract interface class BackendProbe {
  Future<BackendState> check();
}

enum ApiFailure { session, forbidden, missing, unavailable, incompatible }

ApiFailure publicFailure(int? status) => switch (status) {
  401 => ApiFailure.session,
  403 => ApiFailure.forbidden,
  404 => ApiFailure.missing,
  null => ApiFailure.unavailable,
  _ => ApiFailure.incompatible,
};

bool mayOfferSignIn(AuthProvider provider) =>
    provider.provider == 'EMAIL' && provider.availability == 'AVAILABLE';

String planningState(PlanningJobStatus job) => switch (job.state) {
  'QUEUED' || 'RUNNING' || 'SUCCEEDED' || 'FAILED' || 'CANCELLED' => job.state,
  _ => 'UNKNOWN',
};

class PublicApiProbe implements BackendProbe {
  PublicApiProbe(this.origin, {HttpClientAdapter? adapter})
    : _adapter = adapter;

  final Uri? origin;
  final HttpClientAdapter? _adapter;

  Future<AuthProviders?> providers() async {
    final target = origin;
    if (target == null) return null;
    final dio = Dio(
      BaseOptions(
        baseUrl: target.origin,
        connectTimeout: const Duration(seconds: 3),
        receiveTimeout: const Duration(seconds: 4),
        sendTimeout: const Duration(seconds: 3),
        followRedirects: false,
        maxRedirects: 0,
      ),
    );
    final adapter = _adapter;
    if (adapter != null) dio.httpClientAdapter = adapter;
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          if (options.uri.origin != target.origin ||
              options.headers.keys.any(
                (name) => name.toLowerCase() == 'authorization',
              )) {
            handler.reject(DioException(requestOptions: options));
            return;
          }
          handler.next(options);
        },
      ),
    );
    final api = EatLandSdk(dio: dio, interceptors: []).getDefaultApi();
    try {
      return (await api.listAuthProviders().timeout(
        const Duration(seconds: 5),
      )).data;
    } finally {
      dio.close(force: true);
    }
  }

  @override
  Future<BackendState> check() async {
    if (origin == null) return BackendState.unavailable;
    try {
      return await providers() == null
          ? BackendState.error
          : BackendState.available;
    } on DioException catch (error) {
      return publicFailure(error.response?.statusCode) == ApiFailure.unavailable
          ? BackendState.unavailable
          : BackendState.error;
    } on Exception {
      return BackendState.error;
    }
  }
}
