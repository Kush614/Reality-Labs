// Portrait for menus (dashboard, rewards, bounties, upload); landscape only where 16:9 video needs it
// (recording, scrubbing a clip, the predicted-vs-real result).
import { useEffect } from 'react';
import * as ScreenOrientation from 'expo-screen-orientation';

// 'any' = follow how the phone is held (recording and watching video work either way).
export function useOrientation(o: 'portrait' | 'landscape' | 'any') {
  useEffect(() => {
    ScreenOrientation.lockAsync(
      o === 'portrait' ? ScreenOrientation.OrientationLock.PORTRAIT_UP
        : o === 'landscape' ? ScreenOrientation.OrientationLock.LANDSCAPE : ScreenOrientation.OrientationLock.ALL,
    ).catch(() => {});
  }, [o]);
}
