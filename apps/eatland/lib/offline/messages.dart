import 'repository.dart';

String storageMessage(StorageFailure error) => switch (error) {
  StorageFailure.unavailable =>
    'В этой сборке защищённое хранилище недоступно. Ввод данных отключён.',
  StorageFailure.key =>
    'Ключ недоступен. Проверьте разблокировку устройства и повторите попытку.',
  StorageFailure.schema =>
    'Версия данных несовместима. Проверьте обновления приложения.',
  StorageFailure.conflict =>
    'Данные изменились. Вернитесь на главную и откройте профиль заново.',
  StorageFailure.damaged =>
    'Не удалось прочитать профиль. Автоматический сброс отключён.',
  StorageFailure.io =>
    'Ошибка хранилища. Проверьте свободное место и повторите попытку.',
};
