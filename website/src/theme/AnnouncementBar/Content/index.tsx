import React, {type ReactNode} from 'react';
import clsx from 'clsx';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import type {Props} from '@theme/AnnouncementBar/Content';
import useManualHome from '@site/src/hooks/useManualHome';
import useBaseUrl from '@docusaurus/useBaseUrl';
import styles from './styles.module.css';

type ReleaseBanner = {ja: string; en: string};

// One bar for both manuals: the Japanese text on the Japanese pages, the English text elsewhere. Both texts are
// made at build time from the newest changelog sections (plugins/release-banner.cjs); this only chooses.
export default function AnnouncementBarContent(props: Props): ReactNode {
  const {siteConfig} = useDocusaurusContext();
  const banner = siteConfig.customFields?.releaseBanner as ReleaseBanner | null | undefined;
  const japanese = useManualHome() === useBaseUrl('/ja/');
  const html = banner ? (japanese ? banner.ja : banner.en) : '';
  return (
    <div
      {...props}
      className={clsx(styles.content, props.className)}
      // Built from the changelog headings, escaped in release-banner.cjs.
      // eslint-disable-next-line react/no-danger
      dangerouslySetInnerHTML={{__html: html}}
    />
  );
}
