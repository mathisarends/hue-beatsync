class BeatSyncError(Exception):
    pass


class InvalidSettingError(BeatSyncError):
    pass


class AudioInputError(BeatSyncError):
    pass


class AreaBusyError(BeatSyncError):
    pass


class SyncStateError(BeatSyncError):
    pass
