import {useLocation} from '@docusaurus/router';
import useBaseUrl from '@docusaurus/useBaseUrl';

// Japanese and English are separate docs plugins, rather than i18n locales.
export default function useManualHome(): string {
  const {pathname} = useLocation();
  const japaneseHome = useBaseUrl('/ja/');
  const englishHome = useBaseUrl('/');
  return pathname === japaneseHome.slice(0, -1) || pathname.startsWith(japaneseHome)
    ? japaneseHome
    : englishHome;
}
