# Knowledge Website (`website_knowledge`)

Auto-installed bridge linking **Knowledge** and **Website**.

## Capabilities

- Publish Knowledge articles and recursively cascade publication state across descendants.
- Auto-publish new sub-articles created by internal users beneath an already published parent.
- Standalone frameless public reader at `/knowledge/article/<id>` with collapsible resizable navigation sidebar, asynchronous article transitions, scoped sub-article search, placeholder cards for restricted embedded views, and print styling.
- **Share to web** switch and quick **Copy Link** action directly inside the Knowledge Share popover.
- Website-wide search scope covering published non-template articles.
- Portal home counter scoping so web-published articles without direct membership are excluded.
- Internal users may read a Knowledge cover when at least one linked article is published on the website (base cover access rules still apply alongside, and write/create/delete rules are unchanged).

## Screenshots

![Frameless public Knowledge reader with sidebar tree and embedded view lock card](../../docs/assets/website_knowledge/13-knowledge-public-article.png)

![Knowledge Share popover with Share to web switch and Copy Link (Light)](../../docs/assets/website_knowledge/14-knowledge-share-to-web-popover.png)

![Knowledge Share popover with Share to web switch and Copy Link (Dark)](../../docs/assets/website_knowledge/19-knowledge-share-to-web-popover.dark.png)

![Frameless public Knowledge reader (Mobile 390x844)](../../docs/assets/website_knowledge/23-knowledge-public-article.mobile.png)
