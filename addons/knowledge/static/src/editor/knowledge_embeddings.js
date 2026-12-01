// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import {
    MAIN_EMBEDDINGS,
    READONLY_MAIN_EMBEDDINGS,
} from "@html_editor/others/embedded_components/embedding_sets";
import {
    articleIndexEmbedding,
    readonlyArticleIndexEmbedding,
} from "./embedded_components/article_index/article_index";
import {
    clipboardEmbedding,
    readonlyClipboardEmbedding,
} from "./embedded_components/clipboard/clipboard";
import { makeDynamicPlaceholderEmbedding } from "./embedded_components/dynamic_placeholder/dynamic_placeholder";
import {
    embeddedViewEmbedding,
    readonlyEmbeddedViewEmbedding,
} from "./embedded_components/embedded_view/embedded_view";
import {
    foldableSectionEmbedding,
    readonlyFoldableSectionEmbedding,
} from "./embedded_components/foldable_section/foldable_section";
import {
    readonlyViewLinkEmbedding,
    viewLinkEmbedding,
} from "./embedded_components/view_link/view_link";

export const KNOWLEDGE_EMBEDDINGS = [
    ...MAIN_EMBEDDINGS,
    clipboardEmbedding,
    foldableSectionEmbedding,
    articleIndexEmbedding,
    embeddedViewEmbedding,
    viewLinkEmbedding,
];

export const READONLY_KNOWLEDGE_EMBEDDINGS = [
    ...READONLY_MAIN_EMBEDDINGS,
    readonlyClipboardEmbedding,
    readonlyFoldableSectionEmbedding,
    readonlyArticleIndexEmbedding,
    readonlyEmbeddedViewEmbedding,
    readonlyViewLinkEmbedding,
];

export const HISTORY_KNOWLEDGE_EMBEDDINGS = [
    ...READONLY_MAIN_EMBEDDINGS,
    readonlyClipboardEmbedding,
    readonlyFoldableSectionEmbedding,
    makeDynamicPlaceholderEmbedding("articleIndex"),
    makeDynamicPlaceholderEmbedding("view"),
    readonlyViewLinkEmbedding,
];
