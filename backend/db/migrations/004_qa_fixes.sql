-- Headlines saved as only spaces cannot be clicked on the website.
UPDATE articles SET title='Untitled story' WHERE btrim(title)='';
