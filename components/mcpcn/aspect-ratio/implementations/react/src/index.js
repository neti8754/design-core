import React from 'react';
import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';

// Adapted from mcpcn AspectRatio (MIT); see ../../contract/LICENSE.
export function AspectRatio({ratio,className,...props}) {
  return React.createElement('div',{
    'data-slot':'aspect-ratio',
    style:{'--ratio':ratio},
    className:twMerge(clsx('relative aspect-(--ratio)',className)),
    ...props
  });
}
