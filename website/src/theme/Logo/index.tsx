import React, {type ReactNode} from 'react';
import OriginalLogo from '@theme-original/Logo';
import type {Props} from '@theme/Logo';
import useManualHome from '@site/src/hooks/useManualHome';

export default function Logo(props: Props): ReactNode {
  return <OriginalLogo {...props} to={useManualHome()} />;
}
