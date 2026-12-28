import fs from 'node:fs';
import path from 'node:path';
import {themes as prismThemes} from 'prism-react-renderer';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';
import type {Options as DocsOptions} from '@docusaurus/plugin-content-docs';

// This runs in Node.js - Don't use client-side code here (browser APIs, JSX...)

// リポジトリ固有の値はここに集約する。姉妹リポジトリへ website/ をコピーして
// 使うときは、このオブジェクトだけ書き換えれば動く。
const SITE = {
  title: 'AC9 Cloth Sim',
  tagline: 'Blender add-on documentation',
  org: 'openfashion-labs',
  repo: 'ac9_cloth_sim',
  // ページ閲覧の計測サービスのサイトトークン（ページに埋め込まれる公開の値）。
  // 空なら計測のスクリプトを出さない。cookie を使わず、個人を追跡しない（数字は開発元だけが見る）。
  analyticsToken: '3d093abd22bb4fbcb8019f54c251d9be',
};

const repoUrl = `https://github.com/${SITE.org}/${SITE.repo}`;

// The languages of the manual: one table shared with the add-on (its manual links read the same file).
// Docusaurus builds the site once per locale; each build reads its own docs/<locale>/ folder, so the
// manuscripts stay where they are (no copy into website/i18n/).
type Language = {site: string; htmlLang: string; label: string; blender: string[]; browser: string[]};
const LANGUAGES: {default: string; languages: Language[]} = JSON.parse(
  fs.readFileSync(path.resolve(__dirname, '../ac9_cloth_sim/docs_languages.json'), 'utf8'));
const locales = LANGUAGES.languages.map((l) => l.site);
const currentLocale = process.env.DOCUSAURUS_CURRENT_LOCALE && locales.includes(process.env.DOCUSAURUS_CURRENT_LOCALE)
  ? process.env.DOCUSAURUS_CURRENT_LOCALE : LANGUAGES.default;
for (const locale of locales) {
  if (!fs.existsSync(path.resolve(__dirname, `../docs/${locale}`))) {
    throw new Error(`docs_languages.json lists ${locale} but docs/${locale} is missing`);
  }
}

// ドキュメント本体 (docs/<言語>) はリポジトリルートに置かれる (website/ の外)。
// 無い間は docs プラグインを外して準備中ページ (src/pages/index.md) を "/" に出す。
const hasDocs = fs.existsSync(path.resolve(__dirname, `../docs/${LANGUAGES.default}`));
const {generateChangelogPages, placeChangelogInSidebar} = require('./plugins/changelog-pages.cjs') as {
  generateChangelogPages: (root: string) => void;
  placeChangelogInSidebar: <T extends {type: string}>(items: T[]) => T[];
};

// Group user-facing references with task guides without changing their URLs.
const sidebarItemsGenerator: NonNullable<DocsOptions['sidebarItemsGenerator']> = async (args) => {
  const items = await args.defaultSidebarItemsGenerator(args);
  if (args.item.dirName !== '.') return items;
  const taskGuides = items.find((item) => item.type === 'category' &&
    item.items.some((child) => child.type === 'doc' && child.id === 'features/screen'));
  if (!taskGuides || taskGuides.type !== 'category') {
    throw new Error('Task guide category missing');
  }
  // The guides are shown as several groups, by the kind of work. features/_category_.json (per language) names each
  // group and its first page. The groups are only in the sidebar, so moving a page between them keeps its URL.
  const groups = (args.categoriesMetadata.features?.customProps?.groups ?? []) as {label: string; from: string}[];
  const starts = groups.map((group) =>
    taskGuides.items.findIndex((item) => item.type === 'doc' && item.id === group.from));
  if (starts[0] !== 0 || starts.some((start, n) => n > 0 && start <= starts[n - 1])) {
    throw new Error('features/_category_.json: customProps.groups must name the first page of each group, in order');
  }
  const categories = groups.map((group, n) =>
    ({...taskGuides, label: group.label, items: taskGuides.items.slice(starts[n], starts[n + 1])}));
  // Pages to look things up in (settings, terms) go together in one group where the first of them is; like the
  // groups above, only in the sidebar.
  const reference = args.categoriesMetadata.features?.customProps?.reference as {label: string; pages: string[]} | undefined;
  const pages = (reference?.pages ?? []).map((id) => {
    const page = items.find((item) => item.type === 'doc' && item.id === id);
    if (!page) throw new Error(`features/_category_.json: customProps.reference names a missing page: ${id}`);
    return page;
  });
  const groupedItems = items.flatMap((item) => {
    if (item === taskGuides) return categories;
    if (reference && item === pages[0]) return [{...taskGuides, label: reference.label, items: pages}];
    return pages.includes(item) ? [] : [item];
  });
  // Source copies can carry an older changelog position. Apply the site order after grouping.
  return placeChangelogInSidebar(groupedItems);
};

// Generate inspectable Markdown/HTML from the overlaid catalog before loading docs.
require('./plugins/installation-pages.cjs').generateInstallationPages(path.resolve(__dirname, '..'));
generateChangelogPages(path.resolve(__dirname, '..'));
// The bar at the top about the newest release, from the newest changelog sections just generated (release-banner.cjs).
// Each locale is its own build, so each build takes the text in its own language.
const releaseBanner = hasDocs
  ? require('./plugins/release-banner.cjs').releaseBanner(path.resolve(__dirname, '..'), `/${SITE.repo}/`)
  : null;
if (releaseBanner && !releaseBanner.texts[currentLocale]) {
  throw new Error(`plugins/release-banner.cjs has no text for ${currentLocale}`);
}

const config: Config = {
  title: SITE.title,
  tagline: SITE.tagline,
  favicon: 'img/favicon.ico',

  future: {
    v4: true, // Improve compatibility with the upcoming Docusaurus v4
  },

  url: `https://${SITE.org}.github.io`,
  baseUrl: `/${SITE.repo}/`,
  // GitHub Pages serves /x as a redirect to /x/; keep canonical and hreflang URLs on the final form.
  trailingSlash: true,

  organizationName: SITE.org,
  projectName: SITE.repo,

  // ページ遷移（History API）ごとにも 1 閲覧として数える（計測側の既定の動き）。
  scripts: SITE.analyticsToken
    ? [
        {
          src: 'https://static.cloudflareinsights.com/beacon.min.js',
          type: 'module',
          'data-cf-beacon': JSON.stringify({token: SITE.analyticsToken}),
        },
      ]
    : [],

  onBrokenLinks: 'throw',
  markdown: {
    // マニュアルの .md は通常の Markdown (CommonMark) として読む。既定の MDX は
    // `<!-- -->` (HTML コメント、screenshot プレースホルダで使われる) を
    // 構文エラーにするため
    format: 'md',
    hooks: {
      onBrokenMarkdownLinks: 'warn',
    },
  },

  // Docusaurus の i18n: 既定の言語は "/"、ほかは "/<site>/"。言語の選択で同じページのまま切り替わり、
  // <html lang>・hreflang・テーマの文言（Next など）が言語ごとに付く。
  i18n: {
    defaultLocale: LANGUAGES.default,
    locales,
    localeConfigs: Object.fromEntries(LANGUAGES.languages.map((l) => [l.site, {label: l.label, htmlLang: l.htmlLang}])),
  },

  presets: [
    [
      'classic',
      {
        docs: hasDocs
          ? {
              path: `../docs/${currentLocale}`,
              routeBasePath: '/',
              sidebarPath: './sidebars.ts',
              sidebarItemsGenerator,
              editUrl: ({docPath}) => `${repoUrl}/tree/main/docs/${currentLocale}/${docPath}`,
            }
          : false,
        blog: false,
        // docs が無い間は src/pages/index.md ("/" の準備中ページ) を出すため
        // pages プラグインを有効にする。docs がある時は "/" の衝突を避けて外す
        pages: hasDocs ? false : {},
        theme: {
          customCss: './src/css/custom.css',
        },
      } satisfies Preset.Options,
    ],
  ],

  // Search over the manual: the index is built with the site and read in the browser, no outside service.
  themes: hasDocs
    ? [
        [
          '@easyops-cn/docusaurus-search-local',
          {
            hashed: true,
            language: ['en', 'ja'],
            docsRouteBasePath: '/',
            docsDir: `../docs/${currentLocale}`,
            indexBlog: false,
            highlightSearchTermsOnTargetPage: true,
            explicitSearchResultPath: true,
          },
        ],
      ]
    : [],

  plugins: [
    // static/ is copied into every locale's build. The extension catalog must exist once, at the site root.
    () => ({
      name: 'one-extension-catalog',
      async postBuild({outDir, i18n}) {
        if (i18n.currentLocale !== i18n.defaultLocale) {
          fs.rmSync(path.join(outDir, 'extensions'), {recursive: true, force: true});
        }
      },
    }),
  ],

  themeConfig: {
    ...(releaseBanner
      ? {announcementBar: {id: releaseBanner.id, content: releaseBanner.texts[currentLocale], isCloseable: true}}
      : {}),
    colorMode: {
      respectPrefersColorScheme: true,
    },
    navbar: {
      title: SITE.title,
      items: [
        ...(hasDocs && locales.length > 1
          ? [{type: 'localeDropdown' as const, position: 'right' as const, className: 'manual-language-dropdown'}]
          : []),
        {
          href: repoUrl,
          label: 'GitHub',
          position: 'right' as const,
        },
      ],
    },
    footer: {
      style: 'dark',
      links: [
        {
          title: 'AC9',
          items: [
            // Labels are translated per locale in i18n/<locale>/docusaurus-theme-classic/footer.json.
            {label: 'About AC9', to: '/about/'},
            {label: 'Contact and Social Media', to: '/about/#contact'},
          ],
        },
      ],
      copyright: `Copyright © ${new Date().getFullYear()} OpenFashion`,
    },
    prism: {
      theme: prismThemes.github,
      darkTheme: prismThemes.dracula,
    },
  } satisfies Preset.ThemeConfig,
};

export default config;
