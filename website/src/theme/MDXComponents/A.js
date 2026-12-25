import React from 'react';
import OriginalA from '@theme-original/MDXComponents/A';

// trailingSlash: true adds "/" to every internal link, also to a file: "…/assets/files/x.svg/" is not found on
// GitHub Pages. A link to a file (an image opened at full size) is an ordinary <a>; pages keep the site's link.
export default function A(props) {
  if (props.href?.includes('/assets/files/')) return <a {...props} />;
  return <OriginalA {...props} />;
}
